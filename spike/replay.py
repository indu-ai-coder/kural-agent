"""T02 replay: stream recorded clips to Gemini Live in real time and log one CSV row per turn.

    uv run python spike/live_cli.py --mode replay --audio spike/audio
        --noise spike/audio/noise_street.wav --snr 10 --model <id>      (one line)

Each clip runs in a fresh session (no context carried over), so runs are repeatable.
Timing (all from the client's clock):
- speech end = when the clip's last voiced frame was sent (`helpers.speech_bounds`);
- TTFA = first audio chunk of the *final* reply - speech end. Replies the server started
  during a mid-sentence pause and then cut off (`interrupted`) are counted as false starts;
- turn_ms = final turn_complete - speech end.
"""

from __future__ import annotations

import asyncio
import csv
import json
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from google.genai import types
from helpers import (
    FRAME_MS,
    PLAYBACK_RATE,
    clip_lang,
    mix_at_snr,
    p50,
    rms,
    speech_bounds,
    split_frames,
)
from mix import noise_offset, read_pcm16, write_pcm16
from session import MIC_MIME, SessionEnded, Variant, build_config, make_client

from kural.shared.config import Settings

FRAME_S = FRAME_MS / 1000
SILENCE_FRAME = bytes(640)
TAIL_SILENCE_S = 1.5  # always sent after the clip, then silence continues until the turn ends
SETTLE_S = 0.6  # after turn_complete, wait this long for a late tool call or more audio
TURN_TIMEOUT_S = 30.0

CSV_COLUMNS = [
    "clip", "lang", "noise", "snr_db", "model", "user_transcript", "agent_transcript",
    "ttfa_ms", "tool_calls", "turn_ms", "error",
    # extras beyond the T02 spec, needed for the gate and T03
    "variant", "false_starts", "speech_end_ms", "tool_ms", "post_tool_ttfa_ms", "connect_ms",
    "prompt", "voice",
]  # fmt: skip

ToolHandler = Callable[[types.FunctionCall], dict]


@dataclass
class TurnRecorder:
    """Collects everything the server sends for one replayed utterance."""

    session: object
    tool_handler: ToolHandler | None = None
    speech_end_t: float | None = None
    reply_start_t: float | None = None
    complete_t: float | None = None
    last_activity_t: float = 0.0
    false_starts: int = 0
    user_text: list[str] = field(default_factory=list)
    agent_text: list[str] = field(default_factory=list)
    audio: bytearray = field(default_factory=bytearray)
    tool_calls: list[dict] = field(default_factory=list)
    tool_ms: list[float] = field(default_factory=list)
    tool_sent_t: float | None = None
    post_tool_audio_t: float | None = None
    on_reply_start: Callable[[float], Awaitable[None] | None] | None = None
    on_interrupted: Callable[[float], None] | None = None
    on_audio: Callable[[bytes], None] | None = None

    async def handle(self, msg: types.LiveServerMessage) -> None:
        """Process one server message (tool calls are answered here)."""
        now = time.perf_counter()
        if msg.go_away:
            raise SessionEnded(f"go_away ({msg.go_away.time_left} left)")
        if msg.tool_call:
            self.last_activity_t = now
            await self._answer_tools(msg.tool_call.function_calls or [])
        content = msg.server_content
        if content:
            self._handle_content(content, now)

    async def _answer_tools(self, calls: list[types.FunctionCall]) -> None:
        responses = []
        for call in calls:
            t0 = time.perf_counter()
            self.tool_calls.append({"name": call.name, "args": dict(call.args or {})})
            if self.tool_handler is None:
                result = {"error": "no tools are available in this run"}
            else:
                result = self.tool_handler(call)
            responses.append(types.FunctionResponse(id=call.id, name=call.name, response=result))
            self.tool_ms.append((time.perf_counter() - t0) * 1000)
        await self.session.send_tool_response(function_responses=responses)
        self.tool_sent_t = time.perf_counter()
        self.post_tool_audio_t = None  # post-tool TTFA is measured from the *last* response
        self.complete_t = None  # the turn continues after the tool response

    def _handle_content(self, content: types.LiveServerContent, now: float) -> None:
        if content.input_transcription and content.input_transcription.text:
            self.user_text.append(content.input_transcription.text)
        if content.interrupted:
            if self.on_interrupted:
                self.on_interrupted(now)
            if self.speech_end_t is None:
                self.false_starts += 1
            self.reply_start_t, self.complete_t = None, None
            self.audio.clear()
            self.agent_text.clear()
        if content.output_transcription and content.output_transcription.text:
            self.agent_text.append(content.output_transcription.text)
        for part in (content.model_turn.parts or []) if content.model_turn else []:
            if part.inline_data and part.inline_data.data:
                self._on_audio(part.inline_data.data, now)
        if content.turn_complete and self.reply_start_t is not None:
            self.complete_t = now

    def _on_audio(self, pcm: bytes, now: float) -> None:
        self.last_activity_t = now
        if self.reply_start_t is None:
            self.reply_start_t = now
            if self.on_reply_start:
                result = self.on_reply_start(now)
                if asyncio.iscoroutine(result):
                    asyncio.ensure_future(result)
        if self.tool_sent_t is not None and self.post_tool_audio_t is None:
            self.post_tool_audio_t = now
        self.audio.extend(pcm)
        if self.on_audio:
            self.on_audio(pcm)

    def finished(self, now: float) -> bool:
        """Final turn_complete seen after speech end, and nothing new for SETTLE_S."""
        return (
            self.speech_end_t is not None
            and self.complete_t is not None
            and now - max(self.complete_t, self.last_activity_t) >= SETTLE_S
        )


@dataclass
class Clip:
    """A clip ready to stream: 20 ms frames plus where its speech starts and ends."""

    name: str
    frames: list[bytes]
    speech_start: int
    speech_end: int

    @classmethod
    def from_pcm(cls, name: str, pcm: bytes, reference: bytes | None = None) -> Clip:
        """Speech bounds come from `reference` (the clean clip) when the audio is a noisy mix."""
        ref_levels = [rms(f) for f in split_frames(reference or pcm)]
        start, end = speech_bounds(ref_levels)
        return cls(name, split_frames(pcm), start, end)


async def stream_clip(session, rec: TurnRecorder, clip: Clip, stop: asyncio.Event) -> None:  # noqa: ANN001
    """Send the clip at real-time pace, then silence until `stop` is set."""
    t0 = time.perf_counter()
    i = 0
    while not stop.is_set():
        frame = clip.frames[i] if i < len(clip.frames) else SILENCE_FRAME
        await session.send_realtime_input(audio=types.Blob(data=frame, mime_type=MIC_MIME))
        if i == clip.speech_end:
            rec.speech_end_t = time.perf_counter()
        i += 1
        await asyncio.sleep(max(0.0, t0 + i * FRAME_S - time.perf_counter()))


async def receive_until_done(session, rec: TurnRecorder, stop: asyncio.Event) -> None:  # noqa: ANN001
    """Feed server messages to the recorder until the final reply is complete."""

    async def pump() -> None:
        while True:
            async for msg in session.receive():
                await rec.handle(msg)

    pump_task = asyncio.create_task(pump())
    try:
        while not rec.finished(time.perf_counter()):
            if pump_task.done():
                pump_task.result()  # re-raise the receive error
                raise RuntimeError("receive loop ended")
            if rec.speech_end_t and time.perf_counter() - rec.speech_end_t > TURN_TIMEOUT_S:
                raise TimeoutError(f"no complete reply within {TURN_TIMEOUT_S:.0f} s")
            await asyncio.sleep(0.02)
    finally:
        stop.set()
        pump_task.cancel()


def _ms(a: float | None, b: float | None) -> int | None:
    return round((a - b) * 1000) if a is not None and b is not None else None


def result_row(rec: TurnRecorder, clip: Clip, base: dict) -> dict:
    """One CSV row from a finished (or failed) turn."""
    complete = rec.complete_t
    return base | {
        "user_transcript": "".join(rec.user_text).strip(),
        "agent_transcript": "".join(rec.agent_text).strip(),
        "ttfa_ms": _ms(rec.reply_start_t, rec.speech_end_t),
        "tool_calls": json.dumps(rec.tool_calls, ensure_ascii=False) if rec.tool_calls else "",
        "turn_ms": _ms(complete, rec.speech_end_t),
        "false_starts": rec.false_starts,
        "speech_end_ms": (clip.speech_end + 1) * FRAME_MS,
        "tool_ms": ";".join(f"{v:.1f}" for v in rec.tool_ms),
        "post_tool_ttfa_ms": _ms(rec.post_tool_audio_t, rec.tool_sent_t),
    }


async def run_turn(
    client, model: str, config: types.LiveConnectConfig, clip: Clip, base: dict,  # noqa: ANN001
    tool_handler: ToolHandler | None = None,
) -> tuple[dict, bytes]:  # fmt: skip
    """Open a fresh session, replay one clip, return (csv row, agent audio)."""
    t0 = time.perf_counter()
    rec: TurnRecorder | None = None
    try:
        async with client.aio.live.connect(model=model, config=config) as session:
            base = base | {"connect_ms": round((time.perf_counter() - t0) * 1000)}
            rec = TurnRecorder(session, tool_handler)
            stop = asyncio.Event()
            sender = asyncio.create_task(stream_clip(session, rec, clip, stop))
            try:
                await receive_until_done(session, rec, stop)
            finally:
                sender.cancel()
        return result_row(rec, clip, base | {"error": ""}), bytes(rec.audio)
    except Exception as exc:  # one bad clip must not stop the batch; the row records why
        row = result_row(rec, clip, base) if rec else base
        return row | {"error": f"{type(exc).__name__}: {exc}"[:300]}, b""


def list_clips(audio_dir: Path, noise: Path | None, only: list[str] | None) -> list[Path]:
    """WAV clips to replay: everything in audio_dir except noise files."""
    clips = sorted(p for p in audio_dir.glob("*.wav") if not p.stem.startswith("noise"))
    if noise is not None:
        clips = [p for p in clips if p.resolve() != noise.resolve()]
    if only:
        clips = [p for p in clips if p.stem in only]
    if not clips:
        raise SystemExit(f"no clips found in {audio_dir}")
    return clips


def conditions(noise: Path | None, snr: float) -> list[tuple[str, float | None, bytes | None]]:
    """Quiet always; plus the noisy condition when --noise is given."""
    out: list[tuple[str, float | None, bytes | None]] = [("none", None, None)]
    if noise is not None:
        out.append((noise.stem.removeprefix("noise_"), snr, read_pcm16(noise)))
    return out


def run_tag(variant_tag: str, prompt: str, voice: str) -> str:
    """File-name tag for a run: variant (unless default), prompt version, voice (if set).

    >>> run_tag("tools", "live_system_v3", "Kore")
    'tools_v3_kore'
    """
    parts = [] if variant_tag == "default" else [variant_tag]
    parts.append(prompt.rsplit("_", 1)[-1] if "_v" in prompt else prompt)
    if voice:
        parts.append(voice.lower())
    return "_".join(parts)


async def replay_all(args, settings: Settings, variant: Variant, tool_handler=None) -> Path:  # noqa: ANN001
    """Replay every clip x condition x repeat; write the CSV and agent audio; return CSV path."""
    model = args.model or settings.live_model_id
    client = make_client(settings)
    config = build_config(settings, variant)
    clips = list_clips(args.audio, args.noise, args.clips)
    out_dir = args.out
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    voice = settings.live_voice_name
    tag = "_" + run_tag(variant.tag(), settings.prompt_live_system, voice)
    csv_path = out_dir / f"{model}{tag}_{stamp}.csv"
    out_dir.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    print(
        f"[replay] model={model} variant={variant.tag()} prompt={settings.prompt_live_system} "
        f"voice={voice or 'default'} clips={len(clips)} -> {csv_path}"
    )
    with csv_path.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        for noise_name, snr, noise_pcm in conditions(args.noise, args.snr):
            for index, path in enumerate(clips):
                clean = read_pcm16(path)
                pcm = clean
                if noise_pcm is not None:
                    offset = noise_offset(index, len(noise_pcm) // 2)
                    pcm = mix_at_snr(clean, noise_pcm, snr, offset)
                clip = Clip.from_pcm(path.stem, pcm, reference=clean)
                for rep in range(args.repeats):
                    base = {
                        "clip": path.stem, "lang": clip_lang(path.stem), "noise": noise_name,
                        "snr_db": "" if snr is None else snr, "model": model,
                        "variant": variant.tag(), "prompt": settings.prompt_live_system,
                        "voice": voice or "default",
                    }  # fmt: skip
                    row, audio = await run_turn(client, model, config, clip, base, tool_handler)
                    rows.append(row)
                    writer.writerow(row)
                    fh.flush()
                    suffix = f"_r{rep + 1}" if args.repeats > 1 else ""
                    if audio:
                        name = f"{path.stem}_{noise_name}_{model}{tag}{suffix}.wav"
                        write_pcm16(out_dir / "audio" / name, audio, PLAYBACK_RATE)
                    print_row(row)
    print_summary(rows)
    return csv_path


def print_row(row: dict) -> None:
    """One progress line per turn."""
    status = row.get("error") or f"TTFA_MS={row.get('ttfa_ms')} turn_ms={row.get('turn_ms')}"
    tools = ""
    if row.get("tool_calls"):
        tools = (
            f"\n    TOOLS: {row['tool_calls']} tool_ms={row.get('tool_ms')} "
            f"post_tool_ttfa_ms={row.get('post_tool_ttfa_ms')}"
        )
    print(
        f"  {row['clip']:<14} {row['noise']:<7} {status} false_starts={row.get('false_starts')}"
        f"{tools}\n    USER : {row.get('user_transcript', '')}\n"
        f"    AGENT: {row.get('agent_transcript', '')}",
        flush=True,
    )


def print_summary(rows: list[dict]) -> None:
    """p50 TTFA per noise condition (only successful turns)."""
    for noise in sorted({r["noise"] for r in rows}):
        group = [r for r in rows if r["noise"] == noise]
        ttfa = [r["ttfa_ms"] for r in group if not r.get("error") and r.get("ttfa_ms") is not None]
        errors = sum(1 for r in group if r.get("error"))
        print(
            f"[summary] noise={noise}: turns={len(group)} errors={errors} "
            f"TTFA_MS p50={p50(ttfa)} min={min(ttfa, default=None)} max={max(ttfa, default=None)}"
        )
