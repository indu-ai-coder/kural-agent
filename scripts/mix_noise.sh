#!/usr/bin/env bash
# Mix background noise (street, rain) into a clean speech clip at a target SNR.
# Output: 16 kHz mono PCM16 WAV, same length as the clean clip (noise is looped if shorter).
#
# Usage:   scripts/mix_noise.sh <clean.wav> <noise.wav> <snr_db> <out.wav>
# Example: scripts/mix_noise.sh spike/audio/01_ta.wav spike/audio/noise_street.wav 10 spike/out/01_ta_street10.wav
# Windows: run from Git Bash or Cloud Shell, or use scripts/mix_noise.ps1 in PowerShell.
# Needs:   ffmpeg on PATH.
set -euo pipefail

if [[ $# -ne 4 ]]; then
  echo "usage: $0 <clean.wav> <noise.wav> <snr_db> <out.wav>" >&2
  exit 2
fi
clean="$1"; noise="$2"; snr="$3"; out="$4"
command -v ffmpeg >/dev/null || { echo "ffmpeg not found on PATH" >&2; exit 1; }

# RMS level (ffmpeg volumedetect mean_volume, dB) after resampling to 16 kHz mono
mean_db() {
  ffmpeg -hide_banner -nostats -i "$1" -ac 1 -ar 16000 -af volumedetect -f null - 2>&1 \
    | sed -n 's/.*mean_volume: \(-\{0,1\}[0-9.]*\) dB.*/\1/p' | tail -n 1
}

clean_db="$(mean_db "$clean")"
noise_db="$(mean_db "$noise")"
[[ -n "$clean_db" && -n "$noise_db" ]] || { echo "could not measure levels" >&2; exit 1; }
gain_db="$(awk -v c="$clean_db" -v n="$noise_db" -v s="$snr" 'BEGIN { printf "%.2f", c - s - n }')"

mkdir -p "$(dirname "$out")"
ffmpeg -hide_banner -loglevel error -y -i "$clean" -stream_loop -1 -i "$noise" -filter_complex \
  "[0:a]aresample=16000,aformat=channel_layouts=mono[c];[1:a]aresample=16000,aformat=channel_layouts=mono,volume=${gain_db}dB[n];[c][n]amix=inputs=2:duration=first:normalize=0" \
  -ac 1 -ar 16000 -c:a pcm_s16le "$out"

echo "wrote $out (clean ${clean_db} dB, noise ${noise_db} dB, noise gain ${gain_db} dB, SNR ${snr} dB)"
