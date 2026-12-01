"""Day-1 spike CLI for Gemini Live (native audio, Vertex AI).

    uv sync --group spike
    uv run python spike/live_cli.py --mode mic [--model <id>] [--vad-threshold 150]
    uv run python spike/live_cli.py --mode replay --noise spike/audio/noise_street.wav
        --snr 10 --model <id>      (one line; clips come from --audio, default spike/audio)

    uv run python spike/live_cli.py --mode bargein --model <id>   (T03, 5 repetitions)

Mic mode prints USER:/AGENT: transcripts and TTFA_MS=<n> per turn (local end of speech → first
audio chunk received). Use headphones: on speakers the agent hears itself and interrupts itself.
Replay mode writes spike/out/<model>_<timestamp>.csv (see replay.py); bargein mode see bargein.py.
All modes declare `search_knowledge` with canned S01 results (canned.py); --no-tools turns it off.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import sys
import time
from pathlib import Path

from canned import handle_tool_call, load_declarations
from google.genai import types
from helpers import calibrated_threshold, duration_seconds, is_clean_close, noise_floor, rms
from session import (
    MIC_MIME,
    SessionEnded,
    Variant,
    add_variant_args,
    build_config,
    make_client,
    variant_from_args,
)

from kural.shared.config import Settings, get_settings

CALIBRATION_FRAMES = 50  # first 1 s of mic audio: measure the noise floor


class Transcript:
    """Collects streamed transcription fragments and prints one line per speaker turn."""

    def __init__(self) -> None:
        self._role: str | None = None
        self._text: list[str] = []

    def add(self, role: str, fragment: str) -> None:
        if role != self._role:
            self.flush()
            self._role = role
        self._text.append(fragment)

    def flush(self) -> None:
        if self._role and self._text:
            print(f"{self._role}: {''.join(self._text).strip()}", flush=True)
        self._role, self._text = None, []


class Spike:
    """One Live session: mic sender, receive loop and playback, sharing the local VAD."""

    def __init__(self, session, player, mic, vad) -> None:  # noqa: ANN001 (audio_io types)
        self.session = session
        self.player = player
        self.mic = mic
        self.vad = vad
        self.transcript = Transcript()
        self.turn = 0
        self.ttfa_ms: list[int] = []
        self.peak_rms = 0.0  # loudest mic frame since the last reply started (diagnostics)
        self._in_reply = False  # True from a reply's first audio chunk to turn end/interrupt
        self._tool_sent_t: float | None = None  # for post-tool TTFA

    async def send_mic(self) -> None:
        """Stream every 20 ms mic frame to Live; feed the local VAD on the way."""
        levels: list[float] = []
        while True:
            stamp, frame = await self.mic.frames.get()
            level = rms(frame)
            self.peak_rms = max(self.peak_rms, level)
            if len(levels) < CALIBRATION_FRAMES:
                levels.append(level)
                if len(levels) == CALIBRATION_FRAMES:
                    self._calibrate(levels)
            if self.vad.feed(stamp, frame) == "start":
                self.transcript.flush()
            try:
                blob = types.Blob(data=frame, mime_type=MIC_MIME)
                await self.session.send_realtime_input(audio=blob)
            except Exception as exc:
                if is_clean_close(exc):
                    raise SessionEnded("connection closed (send)") from exc
                raise

    def _calibrate(self, levels: list[float]) -> None:
        """Raise the local VAD threshold to 3x the measured noise floor if that is higher."""
        floor = noise_floor(levels)
        minimum = self.vad.threshold
        self.vad.threshold = calibrated_threshold(minimum, floor)
        print(
            f"[mic] noise floor RMS~{floor:.0f} -> VAD threshold={self.vad.threshold:.0f} "
            f"(max of --vad-threshold {minimum:.0f} and 3x floor)",
            flush=True,
        )

    async def receive(self) -> None:
        """Handle server messages until the session ends (receive() ends at each turn)."""
        while True:
            try:
                async for msg in self.session.receive():
                    if msg.tool_call:
                        await self._answer_tools(msg.tool_call.function_calls or [])
                    self._handle(msg)
            except Exception as exc:
                if is_clean_close(exc):
                    raise SessionEnded("connection closed by server") from exc
                raise

    async def _answer_tools(self, calls: list[types.FunctionCall]) -> None:
        """Answer tool calls with canned results; print tool latency."""
        self.transcript.flush()
        t0 = time.perf_counter()
        responses = [
            types.FunctionResponse(id=c.id, name=c.name, response=handle_tool_call(c))
            for c in calls
        ]
        await self.session.send_tool_response(function_responses=responses)
        self._tool_sent_t = time.perf_counter()
        names = ", ".join(c.name or "?" for c in calls)
        print(f"[tool] {names}: tool_ms={(self._tool_sent_t - t0) * 1000:.1f}", flush=True)

    def _handle(self, msg: types.LiveServerMessage) -> None:
        if msg.go_away:
            left = duration_seconds(msg.go_away.time_left)
            left_text = f"{left:.1f} s" if left is not None else repr(msg.go_away.time_left)
            print(f"[server] go_away, time_left={left_text}", flush=True)
            raise SessionEnded(f"go_away ({left_text} left)")
        content = msg.server_content
        if not content:
            return
        if content.interrupted:
            t0 = time.perf_counter()
            dropped = self.player.clear()
            clear_ms = (time.perf_counter() - t0) * 1000
            self._in_reply = False
            self.transcript.flush()
            print(f"[interrupted] playback cleared in {clear_ms:.2f} ms ({dropped} ms dropped)")
        if content.input_transcription and content.input_transcription.text:
            self.transcript.add("USER", content.input_transcription.text)
        if content.output_transcription and content.output_transcription.text:
            self.transcript.add("AGENT", content.output_transcription.text)
        if content.model_turn:
            for part in content.model_turn.parts or []:
                if part.inline_data and part.inline_data.data:
                    self._on_audio(part.inline_data.data)
        if content.turn_complete:
            self.transcript.flush()
            self._in_reply = False

    def _on_audio(self, pcm: bytes) -> None:
        if self._tool_sent_t is not None:
            post_ms = (time.perf_counter() - self._tool_sent_t) * 1000
            print(f"[tool] post-tool TTFA_MS={post_ms:.0f}", flush=True)
            self._tool_sent_t = None
        if not self._in_reply:  # measure once, on the first chunk of each reply
            self._in_reply = True
            self._measure_ttfa(time.perf_counter())
        self.player.write(pcm)

    def _measure_ttfa(self, now: float) -> None:
        self.turn += 1
        eos = self.vad.take_end_of_speech(now)
        if eos is None:
            print(
                f"[turn {self.turn}] no TTFA: local VAD saw no end of speech "
                f"(peak mic RMS {self.peak_rms:.0f} < threshold {self.vad.threshold:.0f}?"
                " try a lower --vad-threshold)",
                flush=True,
            )
        else:
            ttfa = round((now - eos) * 1000)
            self.ttfa_ms.append(ttfa)
            print(f"[turn {self.turn}] TTFA_MS={ttfa} (peak mic RMS {self.peak_rms:.0f})")
        self.peak_rms = 0.0

    def summary(self) -> str:
        if not self.ttfa_ms:
            return "no TTFA samples"
        ordered = sorted(self.ttfa_ms)
        p50 = ordered[len(ordered) // 2]
        return f"turns={len(ordered)} TTFA_MS p50={p50} min={ordered[0]} max={ordered[-1]}"


async def run_mic(args: argparse.Namespace, settings: Settings, variant: Variant) -> None:
    """Open the Live session and run mic, receive and playback until Ctrl+C."""
    from audio_io import EnergyVad, MicStream, Player  # needs sounddevice + audio devices

    model = args.model or settings.live_model_id
    client = make_client(settings)
    loop = asyncio.get_running_loop()
    player = Player(device=args.output_device)
    mic = MicStream(loop, device=args.input_device)
    vad = EnergyVad(args.vad_threshold, hangover_ms=args.vad_hangover_ms)
    print(
        f"[live] connecting model={model} location={settings.google_cloud_location} "
        f"vad_silence_ms={variant.silence_ms or settings.vad_silence_ms} "
        f"variant={variant.tag()} prompt={settings.prompt_live_system}"
    )
    t0 = time.perf_counter()
    config = build_config(settings, variant)
    async with client.aio.live.connect(model=model, config=config) as session:
        connect_ms = (time.perf_counter() - t0) * 1000
        print(f"[live] connected in {connect_ms:.0f} ms. Speak (Ctrl+C to quit).")
        spike = Spike(session, player, mic, vad)
        player.start()
        mic.start()
        try:
            async with asyncio.TaskGroup() as tg:
                tg.create_task(spike.send_mic())
                tg.create_task(spike.receive())
        except* SessionEnded as group:
            print(f"[live] session ended: {group.exceptions[0]}", flush=True)
        finally:
            mic.close()
            player.close()
            spike.transcript.flush()
            print(f"[summary] {spike.summary()}")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Gemini Live spike CLI")
    p.add_argument("--mode", choices=["mic", "replay", "bargein"], default="mic")
    p.add_argument("--model", help="override LIVE_MODEL_ID (to compare two models)")
    p.add_argument("--no-tools", action="store_true", help="declare no tools (T02 baseline)")
    add_variant_args(p)
    replay = p.add_argument_group("replay mode")
    replay.add_argument("--audio", type=Path, default=Path("spike/audio"), help="clip folder")
    replay.add_argument("--noise", type=Path, help="noise WAV: also runs every clip noisy")
    replay.add_argument("--snr", type=float, default=10.0, help="noisy-condition SNR in dB")
    replay.add_argument(
        "--repeats", type=int, help="runs per clip and condition (replay 1, bargein 5)"
    )
    replay.add_argument("--clips", nargs="+", help="only these clip names, e.g. 06_tanglish")
    replay.add_argument("--out", type=Path, default=Path("spike/out"), help="CSV + audio folder")
    barge = p.add_argument_group("bargein mode")
    barge.add_argument("--long-clip", default="06_tanglish", help="question to interrupt")
    barge.add_argument("--barge-clip", default="10_en", help="clip that interrupts")
    barge.add_argument(
        "--barge-delay-s", type=float, default=1.5, help="answer playback before barging in"
    )
    p.add_argument(
        "--vad-threshold",
        type=float,
        default=150.0,
        help="minimum local RMS threshold for end-of-speech timing (PCM16 units); "
        "raised to 3x the noise floor measured in the first 1 s",
    )
    p.add_argument(
        "--vad-hangover-ms",
        type=int,
        default=300,
        help="silence after which the local VAD ends a speech segment",
    )
    p.add_argument("--input-device", help="sounddevice input device index or name")
    p.add_argument("--output-device", help="sounddevice output device index or name")
    p.add_argument("--list-devices", action="store_true", help="print audio devices and exit")
    args = p.parse_args(argv)
    if args.repeats is None:
        args.repeats = 5 if args.mode == "bargein" else 1
    for name in ("input_device", "output_device"):
        value = getattr(args, name)
        if value is not None and value.isdigit():
            setattr(args, name, int(value))
    return args


def main() -> None:
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(encoding="utf-8")  # Tamil transcripts on a Windows console
    args = parse_args()
    if args.list_devices:
        from audio_io import list_devices

        print(list_devices())
        return
    settings = get_settings()
    tools = [] if args.no_tools else load_declarations()
    handler = None if args.no_tools else handle_tool_call
    variant = variant_from_args(args, tools)
    with contextlib.suppress(KeyboardInterrupt):
        if args.mode == "replay":
            from replay import replay_all

            asyncio.run(replay_all(args, settings, variant, handler))
        elif args.mode == "bargein":
            from bargein import run_bargein

            asyncio.run(run_bargein(args, settings, variant, handler))
        else:
            asyncio.run(run_mic(args, settings, variant))


if __name__ == "__main__":
    main()
