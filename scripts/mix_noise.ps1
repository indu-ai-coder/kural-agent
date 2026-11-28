<#
.SYNOPSIS
  PowerShell version of scripts/mix_noise.sh: mix background noise into a clean clip at a target SNR.
.EXAMPLE
  .\scripts\mix_noise.ps1 spike\audio\01_ta.wav spike\audio\noise_street.wav 10 spike\out\01_ta_street10.wav
.NOTES
  Needs ffmpeg on PATH. Output is 16 kHz mono PCM16 WAV, same length as the clean clip.
#>
param(
    [Parameter(Mandatory = $true)][string]$Clean,
    [Parameter(Mandatory = $true)][string]$Noise,
    [Parameter(Mandatory = $true)][double]$SnrDb,
    [Parameter(Mandatory = $true)][string]$Out
)
$ErrorActionPreference = "Stop"
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { throw "ffmpeg not found on PATH" }

function Get-MeanDb([string]$Path) {
    $log = & ffmpeg -hide_banner -nostats -i $Path -ac 1 -ar 16000 -af volumedetect -f null - 2>&1 | Out-String
    $m = [regex]::Matches($log, "mean_volume:\s*(-?[0-9.]+) dB")
    if ($m.Count -eq 0) { throw "could not measure level of $Path" }
    return [double]::Parse($m[$m.Count - 1].Groups[1].Value, [Globalization.CultureInfo]::InvariantCulture)
}

$cleanDb = Get-MeanDb $Clean
$noiseDb = Get-MeanDb $Noise
$gainDb = ($cleanDb - $SnrDb - $noiseDb).ToString("0.00", [Globalization.CultureInfo]::InvariantCulture)

$dir = Split-Path -Parent $Out
if ($dir) { New-Item -ItemType Directory -Force $dir | Out-Null }
$filter = "[0:a]aresample=16000,aformat=channel_layouts=mono[c];" +
          "[1:a]aresample=16000,aformat=channel_layouts=mono,volume=${gainDb}dB[n];" +
          "[c][n]amix=inputs=2:duration=first:normalize=0"
& ffmpeg -hide_banner -loglevel error -y -i $Clean -stream_loop -1 -i $Noise -filter_complex $filter -ac 1 -ar 16000 -c:a pcm_s16le $Out
if ($LASTEXITCODE -ne 0) { throw "ffmpeg failed" }
Write-Output "wrote $Out (clean $cleanDb dB, noise $noiseDb dB, noise gain $gainDb dB, SNR $SnrDb dB)"
