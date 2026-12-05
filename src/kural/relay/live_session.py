"""One Gemini Live session per client WebSocket, kept alive across go_away and dropped links.

`LiveSessionManager.run()` loops: connect (with the latest session-resumption handle) → pump
(uplink: client audio/text → Live; downlink: Live → client events/audio, tool calls) → when the
link ends, reconnect and resume. Reasons to reconnect:
- `go_away`: the server will close soon. We resume at the next turn boundary (so a reply is never
  cut) or just before the deadline, whichever comes first.
- an abnormal close (1006 and other transient codes, dropped sockets) or a normal server close
  while the client is still here: tell the client `reconnecting`, back off, resume.
Anything else is fatal: `error` to the client and the handler closes with 4500.
The client socket itself is owned by ws_handler and survives every Live reconnect.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import re
import time
from collections import Counter
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Any, Literal, Protocol

from google.genai import types
from pydantic import BaseModel

from kural.relay.lang_tag import tag
from kural.relay.metrics import MetricsConfig, TurnSnapshot, TurnStore, TurnTracker
from kural.relay.readback import ReadbackCheck, check_readback
from kural.relay.session_store import SessionStore
from kural.relay.tool_dedupe import ReadCallCache
from kural.relay.tools import ToolDispatcher, TurnContext, tool_name
from kural.shared.models import (
    ErrorMsg,
    GoAwayMsg,
    InterruptedMsg,
    ReconnectingMsg,
    ResumeUpdateMsg,
    ToolMsg,
    TranscriptMsg,
    TurnCompleteMsg,
)

log = logging.getLogger("kural.relay.live")
MIC_MIME = "audio/pcm;rate=16000"
RECONNECT_CODES = frozenset({1000, 1001, 1006, 1011, 1012, 1013, 1014})
BACKOFF_S = (0.5, 1.0, 2.0)
QUEUE_FRAMES = 250  # ~5 s of 20 ms frames; older audio is dropped first
GO_AWAY_MARGIN_S = 3.0
_DURATION = re.compile(r"^\s*(\d+(?:\.\d+)?)s\s*$")

LiveConnect = Callable[[str, types.LiveConnectConfig], AbstractAsyncContextManager[Any]]
BuildConfig = Callable[[str | None], types.LiveConnectConfig]
PumpEnd = Literal["client_closed", "go_away"]


class ClientSink(Protocol):
    """Where events and audio for the client go (the WebSocket, or a list in tests)."""

    async def send_json(self, msg: BaseModel) -> None: ...
    async def send_bytes(self, data: bytes) -> None: ...


class LiveFatal(Exception):
    """The Live session failed in a way reconnecting won't fix."""


def is_reconnectable(exc: BaseException) -> bool:
    """1006 and friends, dropped sockets and timeouts: resume; anything else is fatal."""
    code = getattr(exc, "code", None)
    if isinstance(code, int) and code in RECONNECT_CODES:
        return True
    if type(exc).__module__.startswith("websockets"):  # ConnectionClosed*
        return True
    return isinstance(exc, (ConnectionError, TimeoutError, OSError))


def duration_ms(value: str | None) -> float | None:
    """Protobuf JSON duration ("50s", "1.5s") in ms."""
    m = _DURATION.match(value or "")
    return float(m.group(1)) * 1000 if m else None


@dataclass
class TurnState:
    """Transcript bookkeeping for the current user turn (data-models.md §4 turn rules)."""

    turn: int = 0
    awaiting_turn: bool = True  # next input transcription starts a new turn
    user_text: str = ""
    user_final_sent: bool = False
    agent_text: str = ""
    model_speaking: bool = False


class LiveSessionManager:
    """Owns the Live link for one client; see module docstring."""

    def __init__(
        self,
        *,
        connect: LiveConnect,
        build_config: BuildConfig,
        model_id: str,
        sink: ClientSink,
        dispatcher: ToolDispatcher,
        store: SessionStore,
        session_id: str,
        uid_hash: str,
        resume_handle: str | None = None,
        backoff_s: tuple[float, ...] = BACKOFF_S,
        on_ready: Callable[[], Awaitable[None]] | None = None,
        metrics: MetricsConfig | None = None,
        turns: TurnStore | None = None,
    ) -> None:
        self.connect, self.build_config, self.model_id = connect, build_config, model_id
        self.sink, self.dispatcher, self.store = sink, dispatcher, store
        self.session_id, self.uid_hash = session_id, uid_hash
        self.handle = resume_handle
        self.backoff_s = backoff_s
        self.on_ready = on_ready  # sends `ready` once, before any other client event
        self.state = TurnState()
        self.lang_counts: Counter[str] = Counter()
        self.connected = asyncio.Event()
        self.closed = asyncio.Event()
        self.connects = 0
        self.dropped_frames = 0
        self.replayed_turns = 0
        self.readback_checks: list[ReadbackCheck] = []  # T13 turns these into a metric
        self._turn_spoken = ""  # everything Kural said in the current user turn
        self._readback_judged: set[int] = set()
        self._queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue(maxsize=QUEUE_FRAMES)
        self._go_away_deadline: float | None = None
        self._tool_tasks: dict[str, asyncio.Task] = {}
        self._answers: set[asyncio.Task] = set()  # one per tool_call message (batched answers)
        self._reads = ReadCallCache()  # repeated read-only calls in a turn (decision 60)
        self._turn_ctx: TurnContext | None = None
        # T13: one latency event + one turns doc per user turn; session stats at close
        self.metrics = TurnTracker(metrics or MetricsConfig(), session_id, turns, self._send,
                                   self._snapshot)  # fmt: skip

    # ------------------------------------------------------------------ client side
    def push_audio(self, frame: bytes) -> None:
        """Queue one PCM16 16 kHz frame from the client (never blocks; drops the oldest)."""
        self.metrics.speech_frame(frame)
        if self._queue.full():
            with contextlib.suppress(asyncio.QueueEmpty):
                self._queue.get_nowait()
            self.dropped_frames += 1
        self._queue.put_nowait(("audio", frame))

    async def push_text(self, text: str) -> None:
        """A typed message starts a new user turn and is that turn's transcript (§4)."""
        self.metrics.user_input()
        await self._finish_turn_texts()
        self._start_turn()
        self.state.user_text = text
        await self._send_user_final()
        await self._queue.put(("text", text))

    async def push_context(self, text: str) -> None:
        """A relay note to the model (e.g. a screen tap's outcome): starts a turn, no transcript.

        The turn's user transcript stays empty, so the note can never pass as a spoken yes.
        """
        await self._finish_turn_texts()
        self._start_turn()
        await self._queue.put(("text", text))

    def close(self) -> None:
        """The client is gone or asked to stop."""
        self.closed.set()

    def context(self) -> TurnContext:
        """The current turn's context (one object per turn, so citations and timings collect)."""
        if self._turn_ctx is None or self._turn_ctx.turn != self.state.turn:
            self._turn_ctx = TurnContext(
                self.session_id, self.state.turn, self.uid_hash, emit=self._send,
                note=self.push_context, metrics=self.metrics.rec,
            )  # fmt: skip
        self._turn_ctx.latest_user_transcript = self.state.user_text
        return self._turn_ctx

    # ------------------------------------------------------------------ main loop
    async def run(self) -> None:
        """Connect, pump, reconnect until the client leaves; raises LiveFatal on hard errors."""
        attempt = 0
        while not self.closed.is_set():
            try:
                async with self.connect(self.model_id, self.build_config(self.handle)) as live:
                    self.connects += 1
                    attempt = 0
                    if self.connects == 1 and self.on_ready is not None:
                        await self.on_ready()
                    self.connected.set()
                    self._requeue_after_connect(replay=self.connects > 1)
                    end = await self._pump(live)
                if end == "client_closed":
                    await self.metrics.flush()
                    return
                log.info("resuming after go_away", extra={"session_id": self.session_id})
                continue
            except LiveFatal:
                raise
            except Exception as exc:
                if self.closed.is_set():
                    return
                if not is_reconnectable(exc):
                    await self._send(ErrorMsg(code="upstream", message=type(exc).__name__))
                    raise LiveFatal(str(exc)) from exc
                attempt += 1
                if attempt > len(self.backoff_s):
                    await self._send(
                        ErrorMsg(code="upstream_unavailable", message="Live reconnect failed")
                    )  # noqa: E501
                    raise LiveFatal("reconnect attempts exhausted") from exc
                log.warning(
                    "live link dropped, reconnecting",
                    extra={
                        "session_id": self.session_id,
                        "attempt": attempt,
                        "error": type(exc).__name__,
                    },
                )  # noqa: E501
                await self._send(ReconnectingMsg(attempt=attempt))
                await asyncio.sleep(self.backoff_s[attempt - 1])

    async def _pump(self, live: Any) -> PumpEnd:
        """Run uplink, downlink and the go_away timer until one of them ends the link."""
        self._go_away_deadline = None
        tasks = {
            asyncio.create_task(self._uplink(live), name="uplink"),
            asyncio.create_task(self._downlink(live), name="downlink"),
            asyncio.create_task(self._deadline(), name="deadline"),
            asyncio.create_task(self.closed.wait(), name="closed"),
        }
        try:
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            for task in [*self._tool_tasks.values(), *self._answers]:
                task.cancel()
            self._tool_tasks.clear()
            self._answers.clear()
        finished = done.pop()
        if finished.get_name() == "closed":
            return "client_closed"
        exc = finished.exception()
        if exc is not None:
            raise exc
        return "go_away"

    async def _uplink(self, live: Any) -> None:
        while True:
            kind, payload = await self._queue.get()
            if kind == "audio":
                blob = types.Blob(data=payload, mime_type=MIC_MIME)
                await live.send_realtime_input(audio=blob)
            else:
                await live.send_realtime_input(text=payload)

    async def _downlink(self, live: Any) -> None:
        """Returns when a go_away can be honoured at a turn boundary; raises on link errors."""
        while True:
            async for msg in live.receive():
                if await self._on_message(live, msg):
                    return

    async def _deadline(self) -> None:
        """Ends the pump when a pending go_away deadline passes (even mid-reply)."""
        while True:
            await asyncio.sleep(0.2)
            if self._go_away_deadline is not None and time.monotonic() >= self._go_away_deadline:
                return

    # ------------------------------------------------------------------ server messages
    async def _on_message(self, live: Any, msg: types.LiveServerMessage) -> bool:
        """Handle one server message; True = reconnect now (go_away at a turn boundary)."""
        if msg.session_resumption_update:
            await self._on_resumption(msg.session_resumption_update)
        if msg.usage_metadata:
            self.metrics.usage(msg.usage_metadata)
        if msg.tool_call:
            self.metrics.activity()
            calls = msg.tool_call.function_calls or []
            runs = [asyncio.create_task(self._run_tool(call)) for call in calls]
            for call, run in zip(calls, runs, strict=True):
                self._tool_tasks[call.id or ""] = run
            if runs:
                self._spawn_answer(live, runs)
        if msg.tool_call_cancellation:
            for call_id in msg.tool_call_cancellation.ids or []:
                if task := self._tool_tasks.pop(call_id, None):
                    task.cancel()
        if msg.server_content:
            await self._on_content(msg.server_content)
        if msg.go_away:
            left = duration_ms(msg.go_away.time_left)
            await self._send(GoAwayMsg(time_left_ms=left))
            margin = max(0.0, (left or 0) / 1000 - GO_AWAY_MARGIN_S)
            self._go_away_deadline = time.monotonic() + margin
        return self._go_away_deadline is not None and not self.state.model_speaking

    async def _on_resumption(self, update: types.LiveServerSessionResumptionUpdate) -> None:
        if update.resumable and update.new_handle:
            self.handle = update.new_handle
            await self.store.set_handle(self.session_id, update.new_handle)
            await self._send(ResumeUpdateMsg(handle=update.new_handle))

    async def _on_content(self, content: types.LiveServerContent) -> None:
        s = self.state
        if content.input_transcription and content.input_transcription.text:
            if s.awaiting_turn:
                self._start_turn()
            s.user_text += content.input_transcription.text
            await self._send(
                TranscriptMsg(turn_id=s.turn, role="user", text=s.user_text, final=False)
            )  # noqa: E501
        if content.model_turn:
            for part in content.model_turn.parts or []:
                if part.inline_data and part.inline_data.data:
                    self.metrics.model_audio()
                    s.model_speaking = True
                    await self._send_user_final()
                    await self.sink.send_bytes(part.inline_data.data)
        if content.output_transcription and content.output_transcription.text:
            self.metrics.activity()
            s.model_speaking = True
            await self._send_user_final()
            s.agent_text += content.output_transcription.text
            await self._send(
                TranscriptMsg(turn_id=s.turn, role="agent", text=s.agent_text, final=False)
            )  # noqa: E501
        if content.interrupted:
            s.model_speaking = False
            await self._send_agent_final()
            await self._send(InterruptedMsg(turn_id=s.turn))
        if content.turn_complete:
            s.model_speaking = False
            spoken = s.agent_text
            await self._finish_turn_texts()
            await self._send(TurnCompleteMsg(turn_id=s.turn))
            s.awaiting_turn = True
            self._turn_spoken = f"{self._turn_spoken} {spoken}".strip()
            self.metrics.turn_complete(tools_in_flight=bool(self._tool_tasks))

    def _spawn_answer(self, live: Any, runs: list[asyncio.Task]) -> None:
        task = asyncio.create_task(self._answer(live, runs))
        self._answers.add(task)
        task.add_done_callback(self._answers.discard)

    async def _answer(self, live: Any, runs: list[asyncio.Task]) -> None:
        """Answer every call of one tool_call message in ONE send_tool_response.

        Sent one by one, the model can speak after the first answer and again after the next,
        repeating itself. Cancelled calls are left out (the model already dropped them).
        """
        done = await asyncio.gather(*runs, return_exceptions=True)
        responses = [r for r in done if isinstance(r, types.FunctionResponse)]
        if responses:
            await live.send_tool_response(function_responses=responses)

    async def _run_tool(self, call: types.FunctionCall) -> types.FunctionResponse:
        """Dispatch one function call; the response always carries the call's id."""
        name = tool_name(call.name)
        ctx = self.context()
        await self._send(ToolMsg(turn_id=ctx.turn, name=name, status="started"))
        t0 = time.perf_counter()
        try:
            args = dict(call.args or {})
            result = await self._reads.run(
                ctx.turn, name, args, lambda: self.dispatcher.handle(name, args, ctx)
            )
        except Exception:  # the dispatcher should never raise; never break the loop
            log.exception("tool failed", extra={"session_id": self.session_id, "tool": name})
            result = {"error": "tool_failed", "instruction": "Apologise briefly; offer to retry."}
        ms = round((time.perf_counter() - t0) * 1000, 1)
        status = "error" if "error" in result else "ok"
        if ctx.metrics is not None:
            outcome = "refused" if result.get("status") == "refused" else status
            ctx.metrics.add_tool(name, ms, outcome)
        await self._send(ToolMsg(turn_id=ctx.turn, name=name, status=status, ms=ms))
        self._tool_tasks.pop(call.id or "", None)
        return types.FunctionResponse(id=call.id, name=call.name, response=result)

    # ------------------------------------------------------------------ helpers
    def _start_turn(self) -> None:
        self.metrics.start(self.state.turn + 1)  # closes the previous turn (snapshot first)
        self._turn_spoken = ""
        s = self.state
        s.turn += 1
        s.awaiting_turn = False
        s.user_text, s.agent_text = "", ""
        s.user_final_sent = False

    async def _send_user_final(self) -> None:
        s = self.state
        if s.user_final_sent or not s.user_text or s.awaiting_turn:
            return
        s.user_final_sent = True
        lang = tag(s.user_text)
        if lang:
            self.lang_counts[lang] += 1
        await self._send(
            TranscriptMsg(turn_id=s.turn, role="user", text=s.user_text, final=True, lang=lang)
        )  # noqa: E501

    async def _send_agent_final(self) -> None:
        s = self.state
        if s.agent_text:
            text, s.agent_text = s.agent_text, ""
            await self._send(
                TranscriptMsg(turn_id=s.turn, role="agent", text=text, final=True, lang=tag(text))
            )  # noqa: E501

    def finish_readback_check(self) -> ReadbackCheck | None:
        """Judge the last user turn's speech against its latest read-back (decision 48).

        Runs once per user turn (when it closes): the model often speaks a proposal across
        several model turns, and only the newest proposal is on the card (older ones in the
        same turn were superseded).
        """
        ctx = self._turn_ctx
        if ctx is None or not ctx.readbacks or ctx.turn in self._readback_judged:
            return None
        self._readback_judged.add(ctx.turn)
        result = check_readback(self._turn_spoken, ctx.readbacks[-1])
        self.readback_checks.append(result)
        fields = {"session_id": self.session_id, "turn": ctx.turn, "hop": "readback",
                  "matched": result.matched, "missing": result.missing,
                  "conflicts": result.conflicts}  # fmt: skip
        log.log(logging.INFO if result.matched else logging.WARNING, "readback check",
                extra={"fields": fields})  # fmt: skip
        return result

    def _snapshot(self) -> TurnSnapshot:
        """The closing turn as the session sees it (called before any reset)."""
        s, ctx = self.state, self._turn_ctx
        current = ctx if ctx is not None and ctx.turn == s.turn else None
        spoken = f"{self._turn_spoken} {s.agent_text}".strip()
        return TurnSnapshot(
            user_text=s.user_text,
            spoken=spoken,
            lang=tag(s.user_text) if s.user_text else None,
            citations=list(current.citations) if current else [],
            readback=self.finish_readback_check() if current else None,
        )

    async def send(self, msg: BaseModel) -> None:
        """Send an event to the client (also seen by metrics: committed writes)."""
        await self._send(msg)

    def on_vad_end(self, t_client_ms: float) -> None:
        self.metrics.vad_end(t_client_ms)

    def on_playback_started(self, turn_id: int, t_client_ms: float, ttfa_ms: float | None) -> None:
        self.metrics.playback_started(turn_id, t_client_ms, ttfa_ms)

    async def _finish_turn_texts(self) -> None:
        await self._send_user_final()
        await self._send_agent_final()

    def _requeue_after_connect(self, replay: bool) -> None:
        """After a (re)connect: drop stale gap audio, keep typed text, replay an open turn.

        A link that dies mid-turn loses that turn: frames sent to the dead link, cancelled tool
        calls, and a resume handle from before the turn. The new session would wait for input
        the engineer already gave, so the open turn's transcript is sent again as text (same
        client turn, no new transcript event). Text still queued is not duplicated.
        """
        kept = []
        while not self._queue.empty():
            item = self._queue.get_nowait()
            if item[0] == "text":
                kept.append(item)
            else:
                self.dropped_frames += 1
        s = self.state
        text = s.user_text.strip()
        if replay and not s.awaiting_turn and text and ("text", s.user_text) not in kept:
            kept.insert(0, ("text", text))
            s.agent_text, s.model_speaking = "", False  # the cut reply starts again
            self.replayed_turns += 1
            fields = {"session_id": self.session_id, "turn": s.turn, "chars": len(text)}
            log.info("replaying the open turn after reconnect", extra={"fields": fields})
        for item in kept:
            self._queue.put_nowait(item)

    async def _send(self, msg: BaseModel) -> None:
        self.metrics.observe(msg)
        committed = getattr(msg, "status", None) == "committed"
        if getattr(msg, "type", None) == "action_update" and committed:
            self._reads.clear()  # a write committed (post_check ran): re-read fresh state
        await self.sink.send_json(msg)


def live_config_builder(settings: Any, tools: list[types.Tool]) -> BuildConfig:
    """LiveConnectConfig per docs/api.md §2, with session resumption (handle may be None)."""
    from kural.shared import prompts

    system = prompts.load("live_system", settings.prompt_live_system)
    speech = None
    if settings.live_voice_name:
        voice = types.PrebuiltVoiceConfig(voice_name=settings.live_voice_name)
        speech = types.SpeechConfig(voice_config=types.VoiceConfig(prebuilt_voice_config=voice))

    def build(handle: str | None) -> types.LiveConnectConfig:
        return types.LiveConnectConfig(
            response_modalities=[types.Modality.AUDIO],
            system_instruction=system,
            tools=tools,
            input_audio_transcription=types.AudioTranscriptionConfig(),
            output_audio_transcription=types.AudioTranscriptionConfig(),
            speech_config=speech,
            realtime_input_config=types.RealtimeInputConfig(
                automatic_activity_detection=types.AutomaticActivityDetection(
                    silence_duration_ms=settings.vad_silence_ms
                )
            ),
            context_window_compression=types.ContextWindowCompressionConfig(
                sliding_window=types.SlidingWindow()
            ),
            session_resumption=types.SessionResumptionConfig(handle=handle),
        )

    return build
