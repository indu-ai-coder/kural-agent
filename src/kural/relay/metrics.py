"""Per-turn latency, cost and outcome metrics (T13, decision 50).

One `TurnRecorder` per user turn collects server timestamps, tool calls, retrieval and adapter
times, Live usage, the read-back verdict and what the turn achieved. When the turn closes the
relay sends exactly one `latency` event and writes exactly one `turns` doc (`TurnStore`).
`SessionStats` adds up read-back fidelity and the first-time-fix proxy for the `sessions` doc.

Definitions:
- client TTFA = `playback_started.t_client_ms - vad_end.t_client_ms` (docs/api.md §1); the
  client may also send `ttfa_ms` itself, which then wins.
- relay_first_audio_ms = first model audio frame sent - user speech end on the server: the
  latest of the last speech-level mic frame, a typed message, or the `vad_end` receipt.
- usage: Live sends one usage block per model response; its prompt count includes the
  conversation so far (that is how it bills), so a turn's usage is the sum of its blocks.
- adapter_ms: time spent inside ops/Sheets adapter calls during the turn (`TimedAdapter`).
"""

from __future__ import annotations

import asyncio
import logging
import time
from array import array
from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from google.genai import types

from kural.relay.readback import ReadbackCheck
from kural.shared.models import (
    LatencyHops,
    LatencyMsg,
    ReadbackResult,
    ToolCallMetric,
    TurnMetrics,
    TurnUsage,
)

TURNS = "turns"
log = logging.getLogger("kural.relay.metrics")


@dataclass(frozen=True)
class MetricsConfig:
    """Prices (USD per million tokens) and switches, from Settings."""

    price_audio_in: float = 3.0
    price_audio_out: float = 12.0
    price_text_in: float = 0.5
    price_text_out: float = 2.0
    store_transcripts: bool = True
    finalize_grace_s: float = 2.0
    speech_peak: int = 1000

    @classmethod
    def from_settings(cls, s: Any) -> MetricsConfig:
        return cls(
            s.price_audio_in_per_m, s.price_audio_out_per_m, s.price_text_in_per_m,
            s.price_text_out_per_m, s.store_transcripts, s.metrics_finalize_grace_s,
            s.metrics_speech_peak,
        )  # fmt: skip


def usage_from(meta: types.UsageMetadata) -> TurnUsage:
    """One Live usage block → token counts by modality (thinking counted separately)."""

    def by_modality(details: list[types.ModalityTokenCount] | None) -> dict[str, int]:
        out: dict[str, int] = {}
        for d in details or []:
            name = str(d.modality).rsplit(".", 1)[-1].upper()
            out[name] = out.get(name, 0) + (d.token_count or 0)
        return out

    prompt, response = (
        by_modality(meta.prompt_tokens_details),
        by_modality(meta.response_tokens_details),
    )
    return TurnUsage(
        input_audio_tokens=prompt.get("AUDIO", 0),
        input_text_tokens=sum(v for k, v in prompt.items() if k != "AUDIO"),
        output_audio_tokens=response.get("AUDIO", 0),
        output_text_tokens=sum(v for k, v in response.items() if k != "AUDIO"),
        thinking_tokens=meta.thoughts_token_count or 0,
    )


def add_usage(a: TurnUsage, b: TurnUsage) -> TurnUsage:
    return TurnUsage(**{k: getattr(a, k) + getattr(b, k) for k in TurnUsage.model_fields})


def cost_usd(u: TurnUsage, cfg: MetricsConfig) -> float:
    """Estimated cost of the usage at the configured per-million prices (rounded to 1e-6)."""
    cost = (
        u.input_audio_tokens * cfg.price_audio_in
        + u.output_audio_tokens * cfg.price_audio_out
        + u.input_text_tokens * cfg.price_text_in
        + (u.output_text_tokens + u.thinking_tokens) * cfg.price_text_out
    ) / 1_000_000
    return round(cost, 6)


def peak(frame: bytes) -> int:
    """Largest absolute PCM16 sample in a frame (0 for empty or odd-length frames)."""
    if not frame or len(frame) % 2:
        return 0
    samples = array("h", frame)
    return max(max(samples), -min(samples))


def ms(a: float | None, b: float | None) -> float | None:
    """(b - a) in ms, rounded; None unless both are set and b >= a."""
    if a is None or b is None or b < a:
        return None
    return round((b - a) * 1000, 1)


@dataclass
class TurnRecorder:
    """Everything measured for one user turn."""

    turn: int
    started_at: float = field(default_factory=time.monotonic)
    relay_first_audio_ms: float | None = None
    first_audio_at: float | None = None
    client_ttfa_ms: float | None = None
    tools: list[ToolCallMetric] = field(default_factory=list)
    embed_ms: float = 0.0
    knn_ms: float = 0.0
    retrieval_ms: float = 0.0
    adapter_ms: float = 0.0
    usage: TurnUsage = field(default_factory=TurnUsage)
    grounded: bool = False
    sr_created: bool = False
    fix_ok: bool = False
    closed: bool = False

    def first_audio(self, now: float, user_end: float | None) -> None:
        if self.first_audio_at is None:
            self.first_audio_at = now
            self.relay_first_audio_ms = ms(user_end, now)

    def add_tool(self, name: str, took_ms: float | None, status: str) -> None:
        self.tools.append(ToolCallMetric(name=name, ms=took_ms, status=status))
        if name == "search_knowledge":
            self.grounded = True

    def add_retrieval(self, timings: dict[str, float]) -> None:
        self.embed_ms += timings.get("embed_ms", 0.0)
        self.knn_ms += timings.get("knn_ms", 0.0)
        self.retrieval_ms += timings.get("total_ms", 0.0)

    def add_usage(self, meta: types.UsageMetadata) -> None:
        self.usage = add_usage(self.usage, usage_from(meta))

    def hops(self) -> LatencyHops:
        tool_ms = [t.ms for t in self.tools if t.ms is not None]
        return LatencyHops(
            relay_first_audio_ms=self.relay_first_audio_ms,
            tool_total_ms=round(sum(tool_ms), 1) if tool_ms else None,
            retrieval_ms=round(self.retrieval_ms, 1) if self.retrieval_ms else None,
            embed_ms=round(self.embed_ms, 1) if self.embed_ms else None,
            knn_ms=round(self.knn_ms, 1) if self.knn_ms else None,
            adapter_ms=round(self.adapter_ms, 1) if self.adapter_ms else None,
        )

    def outcome(self, spoke: bool) -> str | None:
        if self.sr_created:
            return "escalated"
        if self.fix_ok:
            return "fixed"
        return "answered" if self.grounded and spoke else None


@dataclass
class SessionStats:
    """Session totals: read-back fidelity and the first-time-fix proxy (feedback item)."""

    readback_checks: int = 0
    readback_mismatches: int = 0
    resolved: bool = False
    escalated: bool = False

    def add_readback(self, check: ReadbackCheck) -> None:
        self.readback_checks += 1
        self.readback_mismatches += 0 if check.matched else 1

    @property
    def mismatch_rate(self) -> float | None:
        if not self.readback_checks:
            return None
        return round(self.readback_mismatches / self.readback_checks, 3)

    @property
    def outcome(self) -> str:
        return "escalated" if self.escalated else "resolved" if self.resolved else "open"

    def as_doc(self) -> dict[str, Any]:
        return {"readback_checks": self.readback_checks,
                "readback_mismatches": self.readback_mismatches, "resolved": self.resolved,
                "escalated": self.escalated, "outcome": self.outcome}  # fmt: skip


def build_turn(
    rec: TurnRecorder, *, session_id: str, cfg: MetricsConfig, stats: SessionStats,
    user_text: str, spoken: str, lang: str | None, citations: list[str],
    readback: ReadbackCheck | None,
) -> tuple[LatencyMsg, TurnMetrics]:  # fmt: skip
    """The turn's `latency` event and `turns` doc (transcripts only if STORE_TRANSCRIPTS)."""
    hops = rec.hops()
    cost = cost_usd(rec.usage, cfg)
    readback_result = (
        ReadbackResult(matched=readback.matched, missing=readback.missing,
                       conflicts=readback.conflicts) if readback else None
    )  # fmt: skip
    event = LatencyMsg(
        turn_id=rec.turn, ttfa_ms=rec.client_ttfa_ms, hops=hops, grounded=rec.grounded,
        cost_est_usd=cost, readback_matched=readback.matched if readback else None,
        readback_checks=stats.readback_checks, readback_mismatches=stats.readback_mismatches,
        readback_mismatch_rate=stats.mismatch_rate,
    )  # fmt: skip
    doc = TurnMetrics(
        session_id=session_id, turn_id=rec.turn, ended_at=datetime.now(UTC), lang_detected=lang,
        transcript_in=user_text if cfg.store_transcripts else None,
        transcript_out=spoken if cfg.store_transcripts else None,
        tools=rec.tools, citations=citations, ttfa_ms=rec.client_ttfa_ms,
        hops=hops.model_dump(), grounded=rec.grounded, usage=rec.usage, cost_est_usd=cost,
        readback=readback_result, readback_checks=stats.readback_checks,
        readback_mismatches=stats.readback_mismatches, outcome=rec.outcome(bool(spoken.strip())),
    )  # fmt: skip
    return event, doc


# ------------------------------------------------------------------ storage
class TurnStore(Protocol):
    async def write(self, session_id: str, doc: TurnMetrics) -> None: ...


def turn_doc_id(session_id: str, turn: int) -> str:
    return f"{session_id}_{turn:04d}"


class FirestoreTurnStore:
    """`turns` documents, id `{session_id}_{turn:04d}`."""

    def __init__(self, db) -> None:  # noqa: ANN001 (AsyncClient)
        self.db = db

    async def write(self, session_id: str, doc: TurnMetrics) -> None:
        ref = self.db.collection(TURNS).document(turn_doc_id(session_id, doc.turn_id))
        await ref.set(doc.model_dump(mode="python"))


class MemoryTurnStore:
    """TurnStore in a dict (tests and local runs)."""

    def __init__(self) -> None:
        self.docs: dict[str, dict[str, Any]] = {}

    async def write(self, session_id: str, doc: TurnMetrics) -> None:
        self.docs[turn_doc_id(session_id, doc.turn_id)] = doc.model_dump(mode="python")


# ------------------------------------------------------------------ adapter timing
current_turn: ContextVar[TurnRecorder | None] = ContextVar("kural_current_turn", default=None)


class TimedAdapter:
    """Wraps an adapter: every async method call adds its elapsed ms to the current turn.

    The dispatcher sets `current_turn` while a tool runs, so ops-mock / Sheets time lands on
    the right turn without the adapters knowing about metrics.
    """

    def __init__(self, inner: Any) -> None:
        self._inner = inner

    def __getattr__(self, name: str) -> Any:
        attr = getattr(self._inner, name)
        if not callable(attr) or name.startswith("_"):
            return attr
        return _timed(attr)


def _timed(fn: Callable[..., Any]) -> Callable[..., Any]:
    async def call(*args: Any, **kwargs: Any) -> Any:
        t0 = time.perf_counter()
        try:
            return await fn(*args, **kwargs)
        finally:
            if (rec := current_turn.get()) is not None:
                rec.adapter_ms += (time.perf_counter() - t0) * 1000

    return call


# ------------------------------------------------------------------ turn lifecycle
@dataclass(frozen=True)
class TurnSnapshot:
    """What the live session knows about a turn when it closes."""

    user_text: str
    spoken: str
    lang: str | None
    citations: list[str]
    readback: ReadbackCheck | None


class TurnTracker:
    """Owns the current TurnRecorder and closes each user turn exactly once (decision 50).

    A turn closes when the next user turn starts, when the session ends, or after
    `finalize_grace_s` of quiet following a `turn_complete` with no tool still running (the
    model often answers in several parts: an acknowledgement, tools, then the answer).
    Closing sends one `latency` event and writes one `turns` doc.
    """

    def __init__(
        self, cfg: MetricsConfig, session_id: str, store: TurnStore | None,
        send: Callable[[Any], Any], snapshot: Callable[[], TurnSnapshot],
    ) -> None:  # fmt: skip
        self.cfg, self.session_id, self.store = cfg, session_id, store
        self._send, self._snapshot = send, snapshot
        self.stats = SessionStats()
        self.rec: TurnRecorder | None = None
        self.published: list[tuple[LatencyMsg, TurnMetrics]] = []
        self._user_input_at: float | None = None
        self._vad_end_client_ms: float | None = None
        self._timer: Any = None
        self._tasks: set[Any] = set()

    # inputs from the client / live session
    def speech_frame(self, frame: bytes) -> None:
        if peak(frame) >= self.cfg.speech_peak:
            self._user_input_at = time.monotonic()

    def user_input(self) -> None:
        """A typed message or the client's vad_end: the engineer finished speaking."""
        self._user_input_at = time.monotonic()

    def vad_end(self, t_client_ms: float) -> None:
        self._vad_end_client_ms = t_client_ms
        self.user_input()

    def playback_started(self, turn_id: int, t_client_ms: float, ttfa_ms: float | None) -> None:
        """Merge the client TTFA. A vad_end is consumed by the next playback_started, used or
        not: a turn without its own vad_end must not be timed from the previous turn's
        (T14 live, turn 12: 6657 ms from turn 11's vad_end). An early vad_end (sent before the
        relay opened the turn) still waits for its playback."""
        vad_end, self._vad_end_client_ms = self._vad_end_client_ms, None
        rec = self.rec
        if rec is None or rec.turn != turn_id or rec.closed or rec.client_ttfa_ms is not None:
            return
        if ttfa_ms is not None:
            rec.client_ttfa_ms = round(ttfa_ms, 1)
        elif vad_end is not None and t_client_ms >= vad_end:
            rec.client_ttfa_ms = round(t_client_ms - vad_end, 1)

    def start(self, turn: int) -> None:
        """A new user turn: close the previous one first."""
        self._close_later()
        self.rec = TurnRecorder(turn)

    def model_audio(self) -> None:
        if self.rec is not None:
            self.rec.first_audio(time.monotonic(), self._user_input_at)
        self.activity()

    def activity(self) -> None:
        """The model is still busy with this turn: don't close it yet."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None

    def usage(self, meta: types.UsageMetadata) -> None:
        if self.rec is not None:
            self.rec.add_usage(meta)

    def turn_complete(self, tools_in_flight: bool) -> None:
        self.activity()
        if self.rec is None or tools_in_flight:
            return
        rec = self.rec

        async def later() -> None:
            await asyncio.sleep(self.cfg.finalize_grace_s)
            if self.rec is rec:
                await self._close_now()

        self._timer = asyncio.ensure_future(later())

    def observe(self, msg: Any) -> None:
        """Committed writes decide the turn's outcome and the session's first-time-fix proxy."""
        if getattr(msg, "type", None) != "action_update" or msg.status != "committed":
            return
        if msg.action_type == "create_service_request":
            self.stats.escalated = True
            if self.rec is not None:
                self.rec.sr_created = True
        elif msg.action_type == "remote_fix" and msg.post_check and msg.post_check.flag == "ok":
            self.stats.resolved = True
            if self.rec is not None:
                self.rec.fix_ok = True

    async def flush(self) -> None:
        """Session end: close the open turn and wait for every write."""
        self.activity()
        await self._close_now()
        if self._tasks:
            await asyncio.gather(*list(self._tasks), return_exceptions=True)

    # closing
    def _close(self) -> tuple[LatencyMsg, TurnMetrics] | None:
        rec = self.rec
        if rec is None or rec.closed or rec.turn == 0:
            return None
        rec.closed = True
        snap = self._snapshot()
        if snap.readback is not None:
            self.stats.add_readback(snap.readback)
        event, doc = build_turn(
            rec, session_id=self.session_id, cfg=self.cfg, stats=self.stats,
            user_text=snap.user_text, spoken=snap.spoken, lang=snap.lang,
            citations=snap.citations, readback=snap.readback,
        )  # fmt: skip
        if doc.outcome in ("answered", "fixed"):
            self.stats.resolved = True
        return event, doc

    def _close_later(self) -> None:
        self.activity()
        if (built := self._close()) is not None:
            task = asyncio.ensure_future(self._publish(*built))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

    async def _close_now(self) -> None:
        if (built := self._close()) is not None:
            await self._publish(*built)

    async def _publish(self, event: LatencyMsg, doc: TurnMetrics) -> None:
        self.published.append((event, doc))
        try:
            await self._send(event)
        except Exception:  # noqa: BLE001 - the client may be gone at session end
            log.debug("latency event not sent", exc_info=True)
        if self.store is None:
            return
        try:
            await self.store.write(self.session_id, doc)
        except Exception:  # noqa: BLE001 - metrics must never break a session
            log.warning("turn doc write failed", exc_info=True,
                        extra={"fields": {"session_id": self.session_id, "turn": doc.turn_id,
                                          "hop": "metrics"}})  # fmt: skip
