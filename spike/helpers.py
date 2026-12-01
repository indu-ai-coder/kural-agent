"""Pure helpers for the spike CLI (no audio devices), so they can be unit-tested in CI."""

from __future__ import annotations

import math
import re
import statistics
import threading
from array import array

from google.genai import errors
from websockets.exceptions import ConnectionClosedOK

MIC_RATE = 16_000
PLAYBACK_RATE = 24_000
BYTES_PER_SAMPLE = 2
FRAME_MS = 20
FRAME_BYTES = MIC_RATE * FRAME_MS // 1000 * BYTES_PER_SAMPLE  # 640 bytes = 20 ms at 16 kHz
CALIBRATION_FACTOR = 3.0
SPEECH_FLOOR_FACTOR = 10.0  # speech = frames louder than 10x the quietest-10% level
SPEECH_MIN_RMS = 300.0
CLEAN_CLOSE_CODES = frozenset({1000})  # WebSocket "normal closure"
_DURATION = re.compile(r"^\s*(\d+(?:\.\d+)?)s\s*$")


def noise_floor(levels: list[float]) -> float:
    """Noise floor of the calibration window: the median frame RMS.

    The median (not the mean) keeps a short cough or word in the first second from
    inflating the floor.
    """
    if not levels:
        raise ValueError("no calibration frames")
    return float(statistics.median(levels))


def calibrated_threshold(minimum: float, floor: float, factor: float = CALIBRATION_FACTOR) -> float:
    """Local VAD threshold: max(--vad-threshold, factor × noise floor)."""
    if minimum < 0 or floor < 0 or factor <= 0:
        raise ValueError("threshold, floor and factor must be non-negative (factor > 0)")
    return max(minimum, factor * floor)


def duration_seconds(value: str | None) -> float | None:
    """Parse a protobuf JSON Duration such as "50s" or "1.500s"; None if absent or odd."""
    if not value:
        return None
    match = _DURATION.match(value)
    return float(match.group(1)) if match else None


def is_clean_close(exc: BaseException) -> bool:
    """True when the Live WebSocket closed normally (no traceback wanted)."""
    if isinstance(exc, ConnectionClosedOK):
        return True
    return isinstance(exc, errors.APIError) and exc.code in CLEAN_CLOSE_CODES


def rms(frame: bytes) -> float:
    """Root-mean-square level of PCM16 little-endian mono audio (0..32768)."""
    samples = array("h", frame[: len(frame) - len(frame) % 2])
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples))


def split_frames(pcm: bytes, frame_bytes: int = FRAME_BYTES) -> list[bytes]:
    """Split PCM into whole 20 ms frames; a short last frame is zero-padded."""
    frames = [pcm[i : i + frame_bytes] for i in range(0, len(pcm), frame_bytes)]
    if frames and len(frames[-1]) < frame_bytes:
        frames[-1] = frames[-1] + b"\x00" * (frame_bytes - len(frames[-1]))
    return frames


def speech_threshold(levels: list[float]) -> float:
    """Level that counts as speech in a recorded clip: max(300, 10 x the 10th-percentile level).

    The 10th percentile is the clip's own background; the median would be mostly speech and
    put the threshold too high (found on Day 1: speech end was marked ~0.7 s early).
    """
    if not levels:
        raise ValueError("no frames")
    p10 = sorted(levels)[len(levels) // 10]
    return max(SPEECH_MIN_RMS, SPEECH_FLOOR_FACTOR * p10)


def speech_bounds(levels: list[float]) -> tuple[int, int]:
    """(first, last) frame index at or above `speech_threshold`; ValueError if none."""
    threshold = speech_threshold(levels)
    voiced = [i for i, level in enumerate(levels) if level >= threshold]
    if not voiced:
        raise ValueError("no speech found in clip")
    return voiced[0], voiced[-1]


def mix_at_snr(clean: bytes, noise: bytes, snr_db: float, offset: int = 0) -> bytes:
    """Add `noise` (looped from sample `offset`) to `clean` at `snr_db`, clipped to int16.

    SNR uses whole-clip RMS for both signals, the same definition as scripts/mix_noise.sh
    (ffmpeg mean_volume), so spike and eval numbers are comparable.
    """
    speech = array("h", clean)
    background = array("h", noise)
    if not speech or not background:
        raise ValueError("clean and noise must both contain audio")
    speech_rms, noise_rms = rms(clean), rms(noise)
    if noise_rms == 0:
        return bytes(clean)
    gain = speech_rms / (noise_rms * 10 ** (snr_db / 20))
    n = len(background)
    out = array("h", bytes(len(speech) * 2))
    for i, s in enumerate(speech):
        v = s + background[(offset + i) % n] * gain
        out[i] = 32767 if v > 32767 else -32768 if v < -32768 else int(v)
    return out.tobytes()


def clip_lang(stem: str) -> str:
    """Language tag from a clip name: "01_ta" -> "ta", "06_tanglish" -> "tanglish"."""
    _, _, lang = stem.partition("_")
    return lang or "unknown"


def p50(values: list[float]) -> float | None:
    """Median, or None for an empty list."""
    return float(statistics.median(values)) if values else None


class PcmBuffer:
    """Thread-safe PCM16 playback queue that can be flushed instantly (no audio device)."""

    def __init__(self, rate: int = PLAYBACK_RATE) -> None:
        self.rate = rate
        self._buf = bytearray()
        self._lock = threading.Lock()

    def write(self, pcm: bytes) -> None:
        """Queue audio for playback."""
        with self._lock:
            self._buf.extend(pcm)

    def read(self, n: int) -> bytes:
        """Take up to n bytes (what the device callback plays next)."""
        with self._lock:
            chunk = bytes(self._buf[:n])
            del self._buf[:n]
        return chunk

    def clear(self) -> int:
        """Drop everything not yet played; returns the milliseconds of audio dropped."""
        with self._lock:
            dropped = len(self._buf)
            self._buf.clear()
        return self._ms(dropped)

    @property
    def queued_ms(self) -> int:
        """Milliseconds of audio waiting to be played."""
        with self._lock:
            return self._ms(len(self._buf))

    def _ms(self, nbytes: int) -> int:
        return nbytes * 1000 // (self.rate * BYTES_PER_SAMPLE)
