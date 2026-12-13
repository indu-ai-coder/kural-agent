"""One relay session for the voice eval: spoken turns from a WAV, typed turns as text.

A spoken turn streams 20 ms PCM16 frames at real-time pace, then silence like an open mic until
reply audio arrives (the Live API's activity detection needs that silence to end the turn). A
turn ends at `turn_complete` once its speech has been sent, every tool it started has finished
and nothing more arrives within GRACE_S (the model often answers in parts).
"""

from __future__ import annotations

import asyncio
import json
import time
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import websockets

FRAME_BYTES = 640  # 20 ms at 16 kHz PCM16 mono
MIN_TAIL_S = 1.5
MAX_TAIL_S = 20.0
GRACE_S = 4.0
HOUSEKEEPING = {"resume_update", "latency", "ready", "go_away", "reconnecting"}


@dataclass
class TurnRun:
    """Everything the relay sent back for one user turn."""

    mode: str  # "voice" | "text"
    sent: str  # the clip path or the typed text
    user: list[str] = field(default_factory=list)  # final user transcripts (what Live heard)
    agent: list[str] = field(default_factory=list)  # final agent transcripts
    tools: list[tuple[str, str]] = field(default_factory=list)  # (name, final status)
    citations: list[dict[str, Any]] = field(default_factory=list)
    actions: list[dict[str, Any]] = field(default_factory=list)  # action_update events
    interrupted: bool = False
    first_audio_s: float | None = None  # end of speech / text sent → first reply audio
    error: str | None = None

    @property
    def heard(self) -> str:
        return " ".join(self.user) if self.user else (self.sent if self.mode == "text" else "")

    @property
    def spoken(self) -> str:
        return " ".join(self.agent)


def read_wav(path: Path) -> bytes:
    """PCM16 frames of a 16 kHz mono 16-bit WAV."""
    with wave.open(str(path), "rb") as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
            raise ValueError(f"{path}: need 16 kHz mono 16-bit")
        return w.readframes(w.getnframes())


class VoiceSession:
    """A relay WebSocket with a reader task; turns are driven one at a time."""

    def __init__(self, ws: Any) -> None:
        self.ws = ws
        self.events: asyncio.Queue[Any] = asyncio.Queue()
        self.reply_audio = asyncio.Event()
        self._reader = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for message in self.ws:
                if isinstance(message, bytes):
                    self.reply_audio.set()
                await self.events.put(message)
        finally:
            await self.events.put(None)

    async def close(self) -> None:
        try:
            await self.ws.send(json.dumps({"type": "stop"}))
        except websockets.ConnectionClosed:
            pass
        self._reader.cancel()

    # ------------------------------------------------------------------ turns
    async def say(self, pcm: bytes, label: str, timeout_s: float) -> TurnRun:
        run = TurnRun(mode="voice", sent=label)
        speech_done = asyncio.Event()
        marks: dict[str, float] = {}
        sender = asyncio.create_task(self._stream(pcm, speech_done, marks))
        try:
            await asyncio.wait_for(self._collect(run, speech_done, marks), timeout_s)
        except TimeoutError:
            run.error = "timeout"
        finally:
            sender.cancel()
        return run

    async def type(self, text: str, timeout_s: float) -> TurnRun:
        run = TurnRun(mode="text", sent=text)
        done = asyncio.Event()
        done.set()
        marks = {"asked": time.perf_counter()}
        self.reply_audio.clear()
        await self.ws.send(json.dumps({"type": "text", "text": text}))
        try:
            await asyncio.wait_for(self._collect(run, done, marks), timeout_s)
        except TimeoutError:
            run.error = "timeout"
        return run

    async def _stream(self, pcm: bytes, done: asyncio.Event, marks: dict[str, float]) -> None:
        frames = [pcm[i : i + FRAME_BYTES] for i in range(0, len(pcm), FRAME_BYTES)]
        t0, i = time.perf_counter(), 0

        async def send(frame: bytes) -> None:
            nonlocal i
            await self.ws.send(frame)
            i += 1
            await asyncio.sleep(max(0.0, t0 + i * 0.02 - time.perf_counter()))

        for frame in frames:
            await send(frame)
        marks["asked"] = time.perf_counter()
        self.reply_audio.clear()
        done.set()
        while (tail := time.perf_counter() - marks["asked"]) < MIN_TAIL_S or (
            not self.reply_audio.is_set() and tail < MAX_TAIL_S
        ):
            await send(bytes(FRAME_BYTES))
        while True:  # keep the mic open (silence) until the turn is collected
            await send(bytes(FRAME_BYTES))

    async def _collect(self, run: TurnRun, spoken: asyncio.Event, marks: dict[str, float]) -> None:
        open_tools = 0
        while True:
            message = await self.events.get()
            if message is None:
                run.error = run.error or "socket closed"
                return
            if isinstance(message, bytes):
                if spoken.is_set() and run.first_audio_s is None and "asked" in marks:
                    run.first_audio_s = round(time.perf_counter() - marks["asked"], 2)
                continue
            event = json.loads(message)
            open_tools += _apply(run, event)
            if event["type"] == "error":
                run.error = str(event)
                return
            finished = event["type"] == "turn_complete" and open_tools <= 0 and run.agent
            if finished and spoken.is_set() and not await self._more(run, GRACE_S):
                return

    async def _more(self, run: TurnRun, grace_s: float) -> bool:
        """True if the model continues within grace_s (audio, speech, a tool or an action)."""
        deadline = time.perf_counter() + grace_s
        while (left := deadline - time.perf_counter()) > 0:
            try:
                message = await asyncio.wait_for(self.events.get(), left)
            except TimeoutError:
                return False
            if message is None:
                return False
            if isinstance(message, bytes):
                return True
            event = json.loads(message)
            _apply(run, event)
            if event["type"] not in HOUSEKEEPING:
                return True
        return False


def _apply(run: TurnRun, event: dict[str, Any]) -> int:
    """Record one relay event on the turn; returns the change in open tool calls."""
    kind = event["type"]
    if kind == "transcript" and event.get("final"):
        (run.agent if event["role"] == "agent" else run.user).append(event["text"])
    elif kind == "tool":
        if event["status"] == "started":
            return 1
        run.tools.append((event["name"], event["status"]))
        return -1
    elif kind == "citations":
        run.citations.extend(event.get("items") or [])
    elif kind == "action_update":
        run.actions.append(event)
    elif kind == "interrupted":
        run.interrupted = True
    return 0


async def open_session(url: str, token: str, timeout_s: float = 30.0) -> VoiceSession:
    """Connect, send `start`, wait for `ready`."""
    ws = await websockets.connect(url, max_size=None)
    await ws.send(json.dumps({"type": "start", "id_token": token, "resume_handle": None}))

    async def ready() -> None:
        async for message in ws:
            if isinstance(message, str) and json.loads(message)["type"] == "ready":
                return

    await asyncio.wait_for(ready(), timeout_s)
    return VoiceSession(ws)
