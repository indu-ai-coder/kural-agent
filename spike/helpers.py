"""Pure helpers for the spike CLI (no audio devices), so they can be unit-tested in CI."""

from __future__ import annotations

import re
import statistics

from google.genai import errors
from websockets.exceptions import ConnectionClosedOK

CALIBRATION_FACTOR = 3.0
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
