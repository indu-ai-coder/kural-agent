"""Spike audio helpers: framing, speech bounds, SNR mixing, playback buffer, WAV I/O."""

from __future__ import annotations

import math
import struct

import pytest
from helpers import (
    FRAME_BYTES,
    PcmBuffer,
    clip_lang,
    mix_at_snr,
    p50,
    rms,
    speech_bounds,
    speech_threshold,
    split_frames,
)
from mix import noise_offset, read_pcm16, write_pcm16


def tone(amplitude: int, samples: int) -> bytes:
    """Square wave at +/- amplitude (RMS == amplitude)."""
    return struct.pack(f"<{samples}h", *([amplitude, -amplitude] * (samples // 2)))


def test_rms_of_square_wave_and_silence():
    assert rms(tone(1000, 320)) == pytest.approx(1000)
    assert rms(b"") == 0.0
    assert rms(bytes(640)) == 0.0


def test_split_frames_pads_the_last_frame():
    frames = split_frames(bytes(FRAME_BYTES * 2 + 10))
    assert [len(f) for f in frames] == [FRAME_BYTES] * 3


def test_speech_threshold_uses_background_not_median():
    levels = [20.0] * 30 + [2000.0] * 70  # mostly speech: median would be 2000
    assert speech_threshold(levels) == 300.0  # max(300, 10 x 20)
    assert speech_threshold([100.0] * 10) == 1000.0


def test_speech_bounds_finds_first_and_last_voiced_frame():
    levels = [10.0] * 20 + [1500.0] * 30 + [10.0] * 5 + [900.0] * 3 + [10.0] * 40
    assert speech_bounds(levels) == (20, 57)


def test_speech_bounds_without_speech_raises():
    with pytest.raises(ValueError):
        speech_bounds([10.0] * 50)


@pytest.mark.parametrize("snr_db", [0.0, 10.0, 20.0])
def test_mix_at_snr_hits_the_target(snr_db):
    clean = tone(3000, 16000)
    noise = tone(500, 4000)  # shorter: must loop
    mixed = mix_at_snr(clean, noise, snr_db)
    assert len(mixed) == len(clean)
    # square waves in phase: mixed amplitude = clean + noise_gain * noise
    noise_rms = rms(mixed) - rms(clean)
    measured = 20 * math.log10(rms(clean) / noise_rms)
    assert measured == pytest.approx(snr_db, abs=0.1)


def test_mix_at_snr_clips_instead_of_wrapping():
    mixed = mix_at_snr(tone(30000, 320), tone(30000, 320), 0.0)
    assert max(struct.unpack("<320h", mixed)) == 32767


def test_mix_with_silent_noise_returns_clean():
    clean = tone(1000, 320)
    assert mix_at_snr(clean, bytes(640), 10.0) == clean


def test_noise_offset_is_deterministic_and_wraps():
    assert noise_offset(0, 100_000) == 0
    assert noise_offset(1, 100_000) == 48_000
    assert noise_offset(3, 100_000) == 144_000 % 100_000


@pytest.mark.parametrize(
    ("stem", "lang"), [("01_ta", "ta"), ("06_tanglish", "tanglish"), ("x", "unknown")]
)
def test_clip_lang(stem, lang):
    assert clip_lang(stem) == lang


def test_p50():
    assert p50([3, 1, 2]) == 2
    assert p50([]) is None


def test_pcm_buffer_write_read_clear():
    buf = PcmBuffer(rate=24_000)
    buf.write(bytes(48_000))  # 1 s at 24 kHz PCM16
    assert buf.queued_ms == 1000
    assert len(buf.read(4800)) == 4800
    assert buf.clear() == 900
    assert buf.queued_ms == 0
    assert buf.read(10) == b""


def test_wav_roundtrip_and_format_check(tmp_path):
    pcm = tone(1000, 1600)
    path = tmp_path / "a" / "clip.wav"
    write_pcm16(path, pcm, 16_000)
    assert read_pcm16(path) == pcm
    write_pcm16(tmp_path / "b.wav", pcm, 24_000)
    with pytest.raises(ValueError, match="need 16000 Hz"):
        read_pcm16(tmp_path / "b.wav")
