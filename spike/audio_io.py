"""Spike audio I/O: mic capture (16 kHz PCM16 mono, 20 ms frames) and playback (24 kHz).

Throwaway-quality by design (T01), but the timing it reports must be honest:
`EnergyVad` stamps the *last voiced frame* with the time it was captured, so TTFA is
measured from when the speaker actually stopped, not from when the hangover expired.
"""

from __future__ import annotations

import asyncio
import time

import sounddevice as sd
from helpers import FRAME_MS, MIC_RATE, PLAYBACK_RATE, PcmBuffer, rms

MIC_FRAME_SAMPLES = MIC_RATE * FRAME_MS // 1000  # 320 samples = 640 bytes

__all__ = ["EnergyVad", "MicStream", "Player", "list_devices", "rms"]


class MicStream:
    """Captures 20 ms PCM16 frames into an asyncio queue as (capture_time, bytes)."""

    def __init__(self, loop: asyncio.AbstractEventLoop, device: int | str | None = None) -> None:
        self._loop = loop
        self.frames: asyncio.Queue[tuple[float, bytes]] = asyncio.Queue(maxsize=500)
        self._stream = sd.RawInputStream(
            samplerate=MIC_RATE,
            blocksize=MIC_FRAME_SAMPLES,
            channels=1,
            dtype="int16",
            latency="low",
            device=device,
            callback=self._callback,
        )

    def _callback(self, indata, frames, time_info, status) -> None:  # noqa: ANN001 (PortAudio)
        stamp = time.perf_counter()
        self._loop.call_soon_threadsafe(self._put, (stamp, bytes(indata)))

    def _put(self, item: tuple[float, bytes]) -> None:
        if self.frames.full():  # consumer stalled: drop the oldest frame, never block audio
            self.frames.get_nowait()
        self.frames.put_nowait(item)

    def start(self) -> None:
        """Start capturing."""
        self._stream.start()

    def close(self) -> None:
        """Stop and release the device."""
        self._stream.stop()
        self._stream.close()


class Player:
    """24 kHz PCM16 playback fed from a PcmBuffer that can be flushed instantly."""

    def __init__(self, device: int | str | None = None) -> None:
        self.buffer = PcmBuffer(PLAYBACK_RATE)
        self._stream = sd.RawOutputStream(
            samplerate=PLAYBACK_RATE,
            channels=1,
            dtype="int16",
            latency="low",
            device=device,
            callback=self._callback,
        )

    def _callback(self, outdata, frames, time_info, status) -> None:  # noqa: ANN001 (PortAudio)
        need = len(outdata)
        chunk = self.buffer.read(need)
        outdata[: len(chunk)] = chunk
        if len(chunk) < need:
            outdata[len(chunk) :] = b"\x00" * (need - len(chunk))

    def write(self, pcm: bytes) -> None:
        """Queue PCM16 24 kHz mono audio for playback."""
        self.buffer.write(pcm)

    def clear(self) -> int:
        """Drop everything not yet played; returns the milliseconds of audio dropped."""
        return self.buffer.clear()

    @property
    def queued_ms(self) -> int:
        """Milliseconds of audio waiting to be played."""
        return self.buffer.queued_ms

    def start(self) -> None:
        """Start the output stream (plays silence until audio is written)."""
        self._stream.start()

    def close(self) -> None:
        """Stop and release the device."""
        self._stream.stop()
        self._stream.close()


class EnergyVad:
    """Simple local RMS-energy VAD used only to timestamp end of speech for TTFA.

    Speech starts after `min_speech_frames` consecutive frames above `threshold`; it ends
    when no voiced frame has been seen for `hangover_ms`. `end_of_speech` is the capture
    time of the last voiced frame, which is what TTFA is measured from.
    """

    def __init__(self, threshold: float, hangover_ms: int = 300, min_speech_frames: int = 3):
        self.threshold = threshold
        self.hangover_s = hangover_ms / 1000
        self.min_speech_frames = min_speech_frames
        self.in_speech = False
        self.end_of_speech: float | None = None  # set when a segment ends, cleared on use
        self._voiced_run = 0
        self._last_voiced = 0.0

    def feed(self, stamp: float, frame: bytes) -> str | None:
        """Process one frame; returns "start" or "end" on a transition, else None."""
        if rms(frame) >= self.threshold:
            self._voiced_run += 1
            self._last_voiced = stamp
            if not self.in_speech and self._voiced_run >= self.min_speech_frames:
                self.in_speech = True
                self.end_of_speech = None
                return "start"
            return None
        self._voiced_run = 0
        if self.in_speech and stamp - self._last_voiced >= self.hangover_s:
            self.in_speech = False
            self.end_of_speech = self._last_voiced
            return "end"
        return None

    def take_end_of_speech(self, now: float) -> float | None:
        """Return the pending end-of-speech time once (for one TTFA sample), else None.

        If audio arrives while the speaker is still in the hangover window, the last voiced
        frame is used, so an early reply is still measured.
        """
        if self.end_of_speech is not None:
            eos, self.end_of_speech = self.end_of_speech, None
            return eos
        if self.in_speech and now - self._last_voiced >= 0.1:
            self.in_speech = False  # the model decided the turn ended before our hangover
            return self._last_voiced
        return None


def list_devices() -> str:
    """Human-readable device list (for --list-devices)."""
    return str(sd.query_devices())
