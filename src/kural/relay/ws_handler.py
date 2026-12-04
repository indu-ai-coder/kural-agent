"""`WS /ws` protocol (docs/api.md §1): handshake, reader loop, Live session lifecycle.

Order: origin check → `start` within 5 s (4408) → verify the Firebase ID token (4401) BEFORE any
Live session (CLAUDE.md §8 rule 3) → `sessions` doc → open Live → `ready` → stream until the
client stops or leaves. Live failures that reconnecting can't fix close with 4500.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel, TypeAdapter, ValidationError

from kural.relay.auth import AuthError, TokenVerifier, origin_allowed
from kural.relay.guard import ConfirmationGuard, outcome_text
from kural.relay.live_session import BuildConfig, LiveConnect, LiveFatal, LiveSessionManager
from kural.relay.metrics import MetricsConfig, TurnStore
from kural.relay.session_store import SessionStore
from kural.relay.tools import ToolDispatcher
from kural.shared import prompts
from kural.shared.config import Settings
from kural.shared.models import (
    Backends,
    ClientMessage,
    ErrorMsg,
    PlaybackStartedMsg,
    ReadyMsg,
    SessionDoc,
    StartMsg,
    StopMsg,
    TextMsg,
    UiDecisionMsg,
    VadEndMsg,
)

log = logging.getLogger("kural.relay.ws")
START_TIMEOUT_S = 5.0
CONNECT_TIMEOUT_S = 20.0
EXPIRE_EVERY_S = 30.0  # guard.expire_stale timer per session (T12)
CLOSE_NORMAL, CLOSE_AUTH, CLOSE_START_TIMEOUT, CLOSE_UPSTREAM = 4000, 4401, 4408, 4500
_client_msg = TypeAdapter(ClientMessage)


@dataclass
class RelayDeps:
    """Everything the handler needs (real services in main.py, fakes in tests)."""

    settings: Settings
    verifier: TokenVerifier
    store: SessionStore
    connect: LiveConnect
    build_config: BuildConfig
    dispatcher: ToolDispatcher
    guard: ConfirmationGuard | None = None  # T12: UI taps and the expiry timer use it
    turns: TurnStore | None = None  # T13: one `turns` doc per user turn


class WsSink:
    """Serialises sends to one WebSocket (several tasks write to it)."""

    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self._lock = asyncio.Lock()

    async def send_json(self, msg: BaseModel) -> None:
        async with self._lock:
            await self.ws.send_text(msg.model_dump_json(exclude_none=True))

    async def send_bytes(self, data: bytes) -> None:
        async with self._lock:
            await self.ws.send_bytes(data)


async def handle_ws(ws: WebSocket, deps: RelayDeps) -> None:
    """Serve one client connection."""
    await ws.accept()
    if not origin_allowed(ws.headers.get("origin"), deps.settings.allowed_origins_list):
        await ws.close(CLOSE_AUTH, "origin not allowed")
        return
    start = await _receive_start(ws)
    if start is None:
        return
    try:
        user = await deps.verifier.verify(start.id_token)
    except AuthError:
        await ws.close(CLOSE_AUTH, "auth failed")
        return
    session_id = uuid.uuid4().hex
    s = deps.settings
    await deps.store.create(
        SessionDoc(
            session_id=session_id,
            uid_hash=user.uid_hash,
            model_id=s.live_model_id,
            started_at=datetime.now(UTC),
            resume_handle=start.resume_handle,
        )  # fmt: skip
    )
    sink = WsSink(ws)
    ready = ReadyMsg(
        session_id=session_id, model_id=s.live_model_id, resume_handle=start.resume_handle,
        backends=Backends(sr=s.sr_backend, stock=s.stock_backend, netops=s.netops_backend),
    )  # fmt: skip
    manager = LiveSessionManager(
        connect=deps.connect, build_config=deps.build_config, model_id=s.live_model_id,
        sink=sink, dispatcher=deps.dispatcher, store=deps.store, session_id=session_id,
        uid_hash=user.uid_hash, resume_handle=start.resume_handle,
        on_ready=lambda: sink.send_json(ready),  # ready always precedes other events
        metrics=MetricsConfig.from_settings(s), turns=deps.turns,
    )  # fmt: skip
    await _serve(ws, deps, sink, manager, session_id, start)


async def _receive_start(ws: WebSocket) -> StartMsg | None:
    """The first message must be a valid `start` within 5 s."""
    try:
        raw = await asyncio.wait_for(ws.receive_text(), START_TIMEOUT_S)
    except TimeoutError:
        await ws.close(CLOSE_START_TIMEOUT, "start timeout")
        return None
    except (WebSocketDisconnect, KeyError):  # disconnected, or a binary first frame
        with contextlib.suppress(RuntimeError):
            await ws.close(CLOSE_AUTH, "start expected")
        return None
    try:
        return StartMsg.model_validate_json(raw)
    except ValidationError:
        await ws.close(CLOSE_AUTH, "start expected")
        return None


async def _serve(ws, deps, sink, manager, session_id, start) -> None:  # noqa: ANN001
    run = asyncio.create_task(manager.run(), name="live")
    connected = asyncio.create_task(manager.connected.wait())
    done, _ = await asyncio.wait({run, connected}, timeout=CONNECT_TIMEOUT_S,
                                 return_when=asyncio.FIRST_COMPLETED)  # fmt: skip
    if connected not in done:
        connected.cancel()
        run.cancel()
        (outcome,) = await asyncio.gather(run, return_exceptions=True)
        told = isinstance(outcome, LiveFatal)  # the manager already sent an `error`
        await _close_upstream(ws, sink, deps, session_id, told_client=told)
        return
    reader = asyncio.create_task(_reader(ws, sink, manager, deps.guard), name="reader")
    expiry = asyncio.create_task(_expire_loop(deps.guard, session_id, sink), name="expiry")
    try:
        await asyncio.wait({run, reader}, return_when=asyncio.FIRST_COMPLETED)
    finally:  # watchdog: whichever side ends first (or a cancelled handler) stops the other
        manager.close()
        reader.cancel()
        expiry.cancel()
        results = await asyncio.gather(run, reader, expiry, return_exceptions=True)
        with contextlib.suppress(Exception):  # the last turn's metrics, if still open
            await manager.metrics.flush()
        await deps.store.close(
            session_id,
            manager.state.turn,
            dict(manager.lang_counts),
            stats=manager.metrics.stats.as_doc(),
        )
    if isinstance(results[0], LiveFatal):
        await _close(ws, CLOSE_UPSTREAM, "upstream error")
    else:
        await _close(ws, CLOSE_NORMAL, "bye")


async def _expire_loop(guard: ConfirmationGuard | None, session_id: str, sink: WsSink) -> None:
    """Expire this session's stale pending actions every 30 s (data-models §4)."""
    if guard is None:
        return
    while True:
        await asyncio.sleep(EXPIRE_EVERY_S)
        try:
            await guard.expire_stale(session_id, sink.send_json)
        except Exception:  # noqa: BLE001 - a Firestore hiccup must not end the session
            log.warning("expire_stale failed", exc_info=True, extra={"session_id": session_id})


async def _reader(
    ws: WebSocket, sink: WsSink, manager: LiveSessionManager, guard: ConfirmationGuard | None
) -> None:
    """Client → relay: binary audio frames and JSON control messages."""
    while True:
        try:
            message = await ws.receive()
        except (WebSocketDisconnect, RuntimeError):
            return
        if message.get("type") == "websocket.disconnect":
            return
        if (data := message.get("bytes")) is not None:
            manager.push_audio(data)
            continue
        if await _control(message.get("text") or "", sink, manager, guard):
            return


async def _control(
    raw: str, sink: WsSink, manager: LiveSessionManager, guard: ConfirmationGuard | None = None
) -> bool:
    """Handle one JSON control message; True = the client asked to stop."""
    try:
        msg = _client_msg.validate_python(json.loads(raw))
    except (ValueError, ValidationError):
        await sink.send_json(ErrorMsg(code="bad_message", message="unknown or invalid message"))
        return False
    if isinstance(msg, StopMsg):
        return True
    if isinstance(msg, TextMsg):
        await manager.push_text(msg.text)
    elif isinstance(msg, VadEndMsg):  # client timings merge into the turn's latency (T13)
        manager.on_vad_end(msg.t_client_ms)
    elif isinstance(msg, PlaybackStartedMsg):
        manager.on_playback_started(msg.turn_id, msg.t_client_ms, msg.ttfa_ms)
    elif isinstance(msg, UiDecisionMsg):  # a slow write must not block reading audio
        _background(_ui_decision(msg, sink, manager, guard))
    elif isinstance(msg, StartMsg):
        await sink.send_json(ErrorMsg(code="bad_message", message="already started"))
    return False


async def _ui_decision(
    msg: UiDecisionMsg, sink: WsSink, manager: LiveSessionManager, guard: ConfirmationGuard | None
) -> None:
    """A tap on the action card: the same guard.confirm path, via="ui"; then tell the model."""
    if guard is None:
        await sink.send_json(ErrorMsg(code="not_implemented", message="actions are not enabled"))
        return
    action = await guard.store.get(msg.confirmation_id)
    outcome = await guard.confirm(
        session_id=manager.session_id, turn=manager.state.turn,
        confirmation_id=msg.confirmation_id, decision=msg.decision,
        latest_user_transcript=None, via="ui", emit=manager.send,
        notify=manager.push_context,
    )  # fmt: skip
    note = prompts.load("ui_decision_note", 1).format(
        decision=msg.decision, confirmation_id=msg.confirmation_id,
        action_type=action.action_type if action else "an unknown action",
        outcome=outcome_text(outcome),
    )  # fmt: skip
    await manager.push_context(note)


_PENDING: set[asyncio.Task] = set()


def _background(coro) -> None:  # noqa: ANN001
    """Run a control action without blocking the reader; keep a reference until done."""
    task = asyncio.ensure_future(coro)
    _PENDING.add(task)
    task.add_done_callback(_PENDING.discard)


async def _close_upstream(ws, sink, deps, session_id, *, told_client: bool) -> None:  # noqa: ANN001
    if not told_client:  # e.g. the connect timed out
        with contextlib.suppress(Exception):
            await sink.send_json(ErrorMsg(code="upstream", message="could not open Live"))
    await deps.store.close(session_id, 0, {})
    await _close(ws, CLOSE_UPSTREAM, "upstream error")


async def _close(ws: WebSocket, code: int, reason: str) -> None:
    with contextlib.suppress(Exception):
        await ws.close(code, reason)
