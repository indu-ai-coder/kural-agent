"""T03 barge-in measurement: interrupt the agent's answer with a second clip, N times.

    uv run python spike/live_cli.py --mode bargein --model <id>
        [--long-clip 06_tanglish] [--barge-clip 10_en] [--barge-delay-s 1.5] [--repeats 5]

Per repetition (fresh session): stream the long question, wait until the agent's answer has
played for --barge-delay-s (counted from the first audio *after* the tool response when a
tool was called), then stream the barge clip. A simulated speaker drains the playback buffer
in real time. Measured, all on the client clock:
- stop_ms   = barge clip's first voiced frame sent -> server `interrupted` received;
- clear_ms  = `interrupted` received -> playback buffer flushed (local);
- dropped_ms = unplayed agent audio thrown away;
- reply_done = the server had already finished generating when we barged in. Then it sends no
  `interrupted` at all, so the client must flush playback on its own speech detection (T14).
"""

from __future__ import annotations

import asyncio
import csv
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from google.genai import types
from helpers import BYTES_PER_SAMPLE, PLAYBACK_RATE, PcmBuffer, p50
from mix import read_pcm16
from replay import FRAME_S, SILENCE_FRAME, Clip, ToolHandler, TurnRecorder
from session import MIC_MIME, Variant, build_config, make_client

from kural.shared.config import Settings

WAIT_AFTER_BARGE_S = 6.0  # how long to wait for `interrupted` after the barge-in starts
REPLY_TIMEOUT_S = 30.0
CSV_COLUMNS = [
    "rep", "model", "variant", "server_interrupted", "stop_ms", "clear_ms", "dropped_ms",
    "queued_ms_at_barge", "reply_done", "tool_calls", "error",
]  # fmt: skip


@dataclass
class BargeState:
    """Timeline of one barge-in repetition."""

    barge_start_t: float | None = None
    onset_t: float | None = None
    interrupted_t: float | None = None
    clear_ms: float | None = None
    dropped_ms: int | None = None
    queued_ms: int | None = None
    reply_done: bool | None = None


def barge_due(rec: TurnRecorder, delay_s: float, now: float) -> bool:
    """True once the answer has been playing for delay_s (after the tool response, if any)."""
    if rec.speech_end_t is None:
        return False
    ref = rec.post_tool_audio_t if rec.tool_calls else rec.reply_start_t
    return ref is not None and now >= ref + delay_s


async def send_frames(session, rec, long_clip, barge_clip, state, delay_s, stop) -> None:  # noqa: ANN001
    """Real-time sender: long clip, silence, then the barge clip once `barge_due`."""
    t0 = time.perf_counter()
    n = i = 0
    j: int | None = None
    while not stop.is_set():
        if j is None and barge_due(rec, delay_s, time.perf_counter()):
            j = 0
            state.barge_start_t = time.perf_counter()
            state.reply_done = rec.complete_t is not None
        if j is not None and j < len(barge_clip.frames):
            frame = barge_clip.frames[j]
        elif j is None and i < len(long_clip.frames):
            frame = long_clip.frames[i]
        else:
            frame = SILENCE_FRAME
        await session.send_realtime_input(audio=types.Blob(data=frame, mime_type=MIC_MIME))
        if j is None and i == long_clip.speech_end:
            rec.speech_end_t = time.perf_counter()
        if j is not None and j == barge_clip.speech_start:
            state.onset_t = time.perf_counter()
        i, n = i + (j is None), n + 1
        j = None if j is None else j + 1
        await asyncio.sleep(max(0.0, t0 + n * FRAME_S - time.perf_counter()))


async def drain_playback(buffer: PcmBuffer, stop: asyncio.Event) -> None:
    """Simulated speaker: consume 20 ms of audio every 20 ms."""
    step = int(PLAYBACK_RATE * BYTES_PER_SAMPLE * FRAME_S)
    while not stop.is_set():
        buffer.read(step)
        await asyncio.sleep(FRAME_S)


def make_interrupt_hook(state: BargeState, buffer: PcmBuffer):  # noqa: ANN201
    """On the first `interrupted` after the barge-in: time it and flush playback."""

    def hook(now: float) -> None:
        if state.barge_start_t is None or state.interrupted_t is not None:
            return  # a false start inside the question, not our barge-in
        state.interrupted_t = now
        state.queued_ms = buffer.queued_ms
        t0 = time.perf_counter()
        state.dropped_ms = buffer.clear()
        state.clear_ms = (time.perf_counter() - t0) * 1000

    return hook


async def one_rep(client, model, config, long_clip, barge_clip, delay_s, handler) -> dict:  # noqa: ANN001
    """Run one barge-in repetition in a fresh session; returns a CSV row (without rep/model)."""
    state, buffer, stop = BargeState(), PcmBuffer(PLAYBACK_RATE), asyncio.Event()
    async with client.aio.live.connect(model=model, config=config) as session:
        rec = TurnRecorder(session, handler, on_audio=buffer.write)
        rec.on_interrupted = make_interrupt_hook(state, buffer)

        async def pump() -> None:
            while True:
                async for msg in session.receive():
                    await rec.handle(msg)

        tasks = [
            asyncio.create_task(
                send_frames(session, rec, long_clip, barge_clip, state, delay_s, stop)
            ),
            asyncio.create_task(drain_playback(buffer, stop)),
            asyncio.create_task(pump()),
        ]
        try:
            await wait_for_outcome(rec, state, tasks[2])
        finally:
            stop.set()
            for task in tasks:
                task.cancel()
    return {
        "server_interrupted": state.interrupted_t is not None,
        "stop_ms": _ms(state.interrupted_t, state.onset_t),
        "clear_ms": None if state.clear_ms is None else round(state.clear_ms, 3),
        "dropped_ms": state.dropped_ms,
        "queued_ms_at_barge": state.queued_ms,
        "reply_done": state.reply_done,
        "tool_calls": "; ".join(c["name"] for c in rec.tool_calls),
        "error": "",
    }


async def wait_for_outcome(rec: TurnRecorder, state: BargeState, pump: asyncio.Task) -> None:
    """Wait for `interrupted` after the barge-in, or give up after WAIT_AFTER_BARGE_S."""
    t0 = time.perf_counter()
    while True:
        now = time.perf_counter()
        if pump.done():
            pump.result()
            raise RuntimeError("receive loop ended")
        if state.interrupted_t is not None:
            return
        if state.onset_t is not None and now - state.onset_t > WAIT_AFTER_BARGE_S:
            return
        if state.barge_start_t is None and now - t0 > REPLY_TIMEOUT_S + 20:
            raise TimeoutError("agent never answered the long question")
        await asyncio.sleep(0.01)


def _ms(a: float | None, b: float | None) -> int | None:
    return round((a - b) * 1000) if a is not None and b is not None else None


def load_clip(audio_dir: Path, name: str) -> Clip:
    """Clean clip by name from the audio folder."""
    return Clip.from_pcm(name, read_pcm16(audio_dir / f"{name}.wav"))


async def run_bargein(args, settings: Settings, variant: Variant, handler: ToolHandler) -> Path:  # noqa: ANN001
    """Repeat the barge-in N times, write a CSV and print p50s."""
    model = args.model or settings.live_model_id
    client, config = make_client(settings), build_config(settings, variant)
    long_clip = load_clip(args.audio, args.long_clip)
    barge_clip = load_clip(args.audio, args.barge_clip)
    args.out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    csv_path = args.out / f"bargein_{model}_{variant.tag()}_{stamp}.csv"
    print(f"[bargein] model={model} long={args.long_clip} barge={args.barge_clip} "
          f"delay={args.barge_delay_s}s reps={args.repeats} -> {csv_path}")  # fmt: skip
    rows = []
    for rep in range(1, args.repeats + 1):
        base = {"rep": rep, "model": model, "variant": variant.tag()}
        try:
            row = base | await one_rep(
                client, model, config, long_clip, barge_clip, args.barge_delay_s, handler
            )
        except Exception as exc:  # keep going; the row says why
            row = base | {"error": f"{type(exc).__name__}: {exc}"[:300]}
        rows.append(row)
        print(f"  rep {rep}: " + " ".join(f"{k}={row.get(k)}" for k in CSV_COLUMNS[3:]), flush=True)
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    stops = [r["stop_ms"] for r in rows if r.get("stop_ms") is not None]
    clears = [r["clear_ms"] for r in rows if r.get("clear_ms") is not None]
    print(
        f"[summary] barge-in stop_ms p50={p50(stops)} (n={len(stops)}/{len(rows)}) "
        f"clear_ms p50={p50(clears)} reply_done_before_barge="
        f"{sum(1 for r in rows if r.get('reply_done'))}/{len(rows)}"
    )
    return csv_path
