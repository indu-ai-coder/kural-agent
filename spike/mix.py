"""WAV I/O and noise mixing for the spike (pure Python, no numpy).

    uv run python spike/mix.py spike/audio/01_ta.wav spike/audio/noise_street.wav 10
        spike/out/01_ta_noisy.wav      (one line)

Writes a 16 kHz mono PCM16 file you can listen to. Replay mode mixes in memory with the same
function, so what you hear is exactly what the model got.
"""

from __future__ import annotations

import argparse
import wave
from pathlib import Path

from helpers import BYTES_PER_SAMPLE, MIC_RATE, mix_at_snr


def read_pcm16(path: Path, rate: int = MIC_RATE) -> bytes:
    """Read a mono PCM16 WAV at `rate`; raise ValueError for any other format."""
    with wave.open(str(path), "rb") as w:
        fmt = (w.getframerate(), w.getnchannels(), w.getsampwidth())
        if fmt != (rate, 1, BYTES_PER_SAMPLE):
            raise ValueError(
                f"{path}: need {rate} Hz mono 16-bit, got {fmt[0]} Hz, {fmt[1]} ch, "
                f"{fmt[2] * 8}-bit (convert with ffmpeg -ac 1 -ar {rate} -sample_fmt s16)"
            )
        return w.readframes(w.getnframes())


def write_pcm16(path: Path, pcm: bytes, rate: int) -> None:
    """Write mono PCM16 audio to a WAV file (creating parent folders)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(BYTES_PER_SAMPLE)
        w.setframerate(rate)
        w.writeframes(pcm)


def noise_offset(index: int, noise_len_samples: int, step_s: float = 3.0) -> int:
    """Deterministic start sample in the noise file for clip `index` (reproducible runs)."""
    return int(index * step_s * MIC_RATE) % max(noise_len_samples, 1)


def main() -> None:
    p = argparse.ArgumentParser(description="Mix noise into a clean clip at a target SNR")
    p.add_argument("clean", type=Path)
    p.add_argument("noise", type=Path)
    p.add_argument("snr_db", type=float)
    p.add_argument("out", type=Path)
    p.add_argument("--offset-s", type=float, default=0.0, help="start position in the noise")
    args = p.parse_args()
    mixed = mix_at_snr(
        read_pcm16(args.clean),
        read_pcm16(args.noise),
        args.snr_db,
        offset=int(args.offset_s * MIC_RATE),
    )
    write_pcm16(args.out, mixed, MIC_RATE)
    print(f"wrote {args.out} ({len(mixed) / (MIC_RATE * BYTES_PER_SAMPLE):.1f} s)")


if __name__ == "__main__":
    main()
