"""Spike helpers: VAD threshold calibration, go_away duration parsing, clean-close detection."""

from __future__ import annotations

import pytest
from google.genai import errors
from helpers import calibrated_threshold, duration_seconds, is_clean_close, noise_floor
from websockets.exceptions import ConnectionClosedError, ConnectionClosedOK
from websockets.frames import Close


@pytest.mark.parametrize(
    ("minimum", "floor", "expected"),
    [
        (400.0, 31.0, 400.0),  # quiet room: the --vad-threshold minimum wins
        (400.0, 200.0, 600.0),  # noisy room: 3x floor wins
        (400.0, 400 / 3, 400.0),  # tie
        (0.0, 0.0, 0.0),
    ],
)
def test_calibrated_threshold_is_max_of_minimum_and_3x_floor(minimum, floor, expected):
    assert calibrated_threshold(minimum, floor) == pytest.approx(expected)


def test_calibrated_threshold_custom_factor():
    assert calibrated_threshold(100.0, 50.0, factor=5.0) == 250.0


@pytest.mark.parametrize(("minimum", "floor", "factor"), [(-1, 10, 3), (10, -1, 3), (10, 10, 0)])
def test_calibrated_threshold_rejects_bad_input(minimum, floor, factor):
    with pytest.raises(ValueError):
        calibrated_threshold(minimum, floor, factor)


def test_noise_floor_is_median_so_a_word_does_not_inflate_it():
    levels = [30.0] * 45 + [3000.0] * 5  # 0.1 s of speech in the 1 s window
    assert noise_floor(levels) == 30.0


def test_noise_floor_needs_frames():
    with pytest.raises(ValueError):
        noise_floor([])


@pytest.mark.parametrize(
    ("value", "expected"),
    [("50s", 50.0), ("1.500s", 1.5), (" 9s ", 9.0), (None, None), ("", None), ("10m", None)],
)
def test_duration_seconds(value, expected):
    assert duration_seconds(value) == expected


def test_clean_close_websocket_ok():
    assert is_clean_close(ConnectionClosedOK(Close(1000, ""), None))


def test_clean_close_api_error_1000():
    assert is_clean_close(errors.APIError(1000, {"message": "normal closure"}))


@pytest.mark.parametrize("code", [1006, 1011, 429, 500])
def test_other_api_errors_are_not_clean(code):
    assert not is_clean_close(errors.APIError(code, {"message": "boom"}))


def test_abnormal_websocket_close_and_other_exceptions_are_not_clean():
    assert not is_clean_close(ConnectionClosedError(Close(1011, "err"), None))
    assert not is_clean_close(RuntimeError("x"))
