# Day-1 Live API spike

Throwaway code to prove that Gemini Live native audio on Vertex AI understands Tamil, Tanglish and English (also in street noise) and to measure latency honestly. Results go into `docs/spike-report.md`. Nothing here is imported by the relay.

| File | Purpose |
|---|---|
| `live_cli.py` | CLI entry point: `--mode mic` (T01), `replay` (T02), `bargein` (T03) |
| `session.py` | Live config shared by all modes, plus the comparison knobs (`Variant`) |
| `audio_io.py` | Mic capture (16 kHz PCM16 mono, 20 ms frames), 24 kHz playback, local RMS VAD |
| `replay.py` | T02: streams recorded clips in real time, writes the CSV and the agent's audio |
| `mix.py` | WAV I/O and noise mixing at a target SNR (pure Python) |
| `canned.py` | T03: `search_knowledge` declaration from `contracts/tools.json` + canned S01 results |
| `bargein.py` | T03: interrupts the agent's answer with a second clip and times the stop |
| `compare.py` | Before/after table from replay CSVs: TTFA, acknowledgements (fillers), reply script |
| `helpers.py` | Pure, unit-tested helpers (levels, speech bounds, mixing, playback buffer) |
| `audio/` | Your test clips + noise file (gitignored, not committed) |
| `out/` | CSVs and agent audio from replay runs (gitignored) |

## Setup (PowerShell)
```powershell
gcloud auth application-default login          # Vertex AI uses ADC; there are no API keys
uv sync --group spike                          # adds sounddevice (optional group)
Copy-Item .env.example .env                    # if not done yet; set GOOGLE_CLOUD_PROJECT
```
Settings come from `.env` through `kural.shared.config`: `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, `LIVE_MODEL_ID`, `LIVE_VOICE_NAME`, `VAD_SILENCE_MS`, `PROMPT_LIVE_SYSTEM`. Run from the repo root so `.env` is found.

A later plain `uv sync` removes the `spike` group again; re-run `uv sync --group spike` before using the spike.

## Run
```powershell
uv run python spike/live_cli.py --mode mic
uv run python spike/live_cli.py --mode mic --model <other-live-model-id>   # compare models
uv run python spike/live_cli.py --list-devices
uv run python spike/live_cli.py --mode mic --input-device 1 --output-device 4 --vad-threshold 150
```
**Use headphones.** On laptop speakers the mic picks up the agent, and Live's VAD treats that as an interruption.

Output:
```
[live] connected in 1200 ms. Speak (Ctrl+C to quit).
[mic] noise floor RMS~31 -> VAD threshold=150 (max of --vad-threshold 150 and 3x floor)
USER: ONT-ல red light வருது
[turn 1] TTFA_MS=910 (peak mic RMS 1260)
AGENT: ...
[interrupted] playback cleared in 0.02 ms (1840 ms dropped)
[server] go_away, time_left=50.0 s
[live] session ended: go_away (50.0 s left)
[summary] turns=5 TTFA_MS p50=880 min=760 max=1310
```

## Replay mode (T02): fair model comparison
```powershell
uv run python spike/live_cli.py --mode replay --audio spike/audio --noise spike/audio/noise_street.wav --snr 10 --model gemini-live-2.5-flash-native-audio
uv run python spike/live_cli.py --mode replay --audio spike/audio --noise spike/audio/noise_street.wav --snr 10 --model gemini-3.8-live
```
- Every clip in `--audio` (except `noise*.wav`) runs **quiet**, and again **noisy** when `--noise` is given, each in a **fresh session**. That's 10 clips × 2 = 20 turns, about 8 minutes per model.
- Clips are streamed in 20 ms frames at **real-time pace** (never sped up), followed by 1.5 s of silence. Silence keeps flowing until the reply is complete, like an open mic.
- Output: `spike/out/<model>_<timestamp>.csv` and the agent's reply audio in `spike/out/audio/<clip>_<noise>_<model>.wav` (the noise condition is in the name so quiet and noisy don't overwrite each other). Listen to them to judge voice quality and Tamil.
- Clip names give the language: `01_ta.wav` → `ta`, `06_tanglish.wav` → `tanglish`, `09_en.wav` → `en`. Clips must be 16 kHz mono 16-bit.
- Noise is mixed in memory at `--snr` dB (whole-clip RMS, same definition as `scripts/mix_noise.sh`), starting at a fixed offset per clip, so runs are reproducible. To hear a mix: `uv run python spike/mix.py spike/audio/01_ta.wav spike/audio/noise_street.wav 10 spike/out/01_ta_noisy.wav`.
- Options: `--clips 06_tanglish 09_en` (subset), `--repeats 3` (variance), `--out <folder>`.

**Comparing settings** (all modes): `--thinking-budget 0`, `--end-sensitivity high|low`, `--start-sensitivity high|low`, `--silence-ms 300`. The settings appear in the CSV `variant` column and the file name, e.g. `<model>_think0_<timestamp>.csv`.

**CSV columns:** `clip, lang, noise, snr_db, model, user_transcript, agent_transcript, ttfa_ms, tool_calls, turn_ms, error`, then extras: `variant, false_starts, speech_end_ms, tool_ms, post_tool_ttfa_ms, connect_ms, prompt, voice`. File names carry the variant, prompt version and voice, e.g. `gemini-3.8-live_v3_kore_<timestamp>.csv`.
- `ttfa_ms`: the clip's last voiced frame was *sent* → first audio chunk of the **final** reply.
- `turn_ms`: same start → the final `turn_complete`.
- `false_starts`: replies the server began during a pause *inside* the question and then cut off (`interrupted`). These are why live answers felt "broken in between".
- `speech_end_ms`: where speech ends in the clip. The threshold is 10× the clip's quietest-10% level, not the median, which marked the end ~0.7 s early on Day 1.
- `error`: why a turn failed (timeout, API error). One failed clip doesn't stop the batch.

### Comparing prompts and voices
Prompt and voice come from `.env` (`PROMPT_LIVE_SYSTEM`, `LIVE_VOICE_NAME`). Override them for one run in PowerShell:
```powershell
$env:PROMPT_LIVE_SYSTEM="live_system_v3"; $env:LIVE_VOICE_NAME="Kore"
uv run python spike/live_cli.py --mode replay --no-tools --noise spike/audio/noise_street.wav --snr 10 --model gemini-3.8-live
Remove-Item Env:PROMPT_LIVE_SYSTEM, Env:LIVE_VOICE_NAME
uv run python spike/compare.py spike/out/<before>.csv spike/out/<after>.csv
```
`compare.py` counts acknowledgement *sentences* ("Oru nimisham, check panren." is one). It reports turns that repeat one, turns that open with one, and acks with no tool call. It also checks script per clip language: ta → Tamil script, en → no Tamil script, tanglish → English letters.

## Tools and barge-in (T03)
Every mode now declares **one** tool, `search_knowledge`, read from `contracts/tools.json`. When the model calls it, the CLI prints `query_original`, `query_en` and `service_id`, and returns three canned S01 chunks: SOP-FTTH-07 (EN, safety + LOS thresholds), the Tamil NOC night-shift chat about CAB-C14, and ticket TKT-5521. Any other tool name gets an error result. `--no-tools` gives the T02 baseline.

```powershell
# hero question (06_tanglish = S01) with the tool, quiet + noisy
uv run python spike/live_cli.py --mode replay --clips 06_tanglish 02_ta --noise spike/audio/noise_street.wav --snr 10 --model gemini-3.8-live
# barge-in, 5 repetitions
uv run python spike/live_cli.py --mode bargein --model gemini-3.8-live
```
- Replay CSV columns for tools: `tool_calls` (JSON name + args), `tool_ms` (tool_call received → tool_response sent; canned, so ~0), and `post_tool_ttfa_ms` (tool_response sent → first audio after it).
- **Barge-in:** streams `--long-clip` (default `06_tanglish`). Once the answer has played for `--barge-delay-s` (default 1.5 s, counted from the first audio *after* the tool response if a tool was called), it streams `--barge-clip` (default `10_en`). A simulated speaker drains playback in real time. Output: `spike/out/bargein_<model>_<variant>_<timestamp>.csv` and a p50 line:
  - `stop_ms`: barge clip's first voiced frame sent → server `interrupted`;
  - `clear_ms`: `interrupted` → playback buffer flushed (local);
  - `dropped_ms`: unplayed audio thrown away;
  - `reply_done`: the server had already finished generating when you barged in. It then sends **no** `interrupted`, so the client must flush playback on its own speech detection (input for T14).

### How TTFA is measured (mic mode)
`TTFA_MS` = time from **local end of speech** to the **first audio chunk received** from Live (before the playback buffer, so it excludes device output latency of roughly 20–60 ms).
- End of speech is the capture time of the last mic frame whose RMS is at or above `--vad-threshold`, after at least 3 voiced frames (60 ms). A segment ends after `--vad-hangover-ms` (default 300) of quiet, but the timestamp is the last voiced frame, so the hangover does not inflate TTFA.
- TTFA therefore includes the server's `VAD_SILENCE_MS` wait. That is real latency the engineer feels.
- **Auto-calibration:** the first 1 s of mic audio sets the noise floor (median frame RMS, so a stray word doesn't inflate it). The threshold becomes `max(--vad-threshold, 3 × floor)` and is printed. Keep quiet for the first second after `connected`. `--vad-threshold` is the minimum: raise it if noise still counts as speech (TTFA too short or missing); lower it if quiet speech is missed.
- **Session end:** on `go_away` (its `time_left` is printed in seconds) or a normal close (code 1000), the CLI stops and prints `[summary]` without a traceback. Other errors still show a full traceback on purpose.
- If a reply starts without a local end of speech, the CLI prints `[turn n] no TTFA … peak mic RMS …`. That means your speech never crossed the threshold: lower `--vad-threshold` to just under the peak shown. Default minimum is 150 (the dev laptop mic had a floor of ~31 and speech stayed under the old 400).
- One sample per reply. A cough or noise burst that Live ignores can still start a segment; drop such outliers when you fill the report.

## Test checklist (T01 acceptance)
- [ ] `uv run python spike/live_cli.py --mode mic` connects and prints the model, location and noise floor
- [ ] Tamil question in → **spoken Tamil** reply out; `USER:` and `AGENT:` lines are in Tamil script
- [ ] Tanglish in → Tanglish out; English in → English out
- [ ] `TTFA_MS=<n>` printed once per turn; values look plausible (sub-second to ~1.5 s)
- [ ] Interrupt mid-reply (start talking while the agent speaks) → audio stops within a fraction of a second, and `[interrupted] playback cleared` is printed
- [ ] `--model <other id>` connects to the second model
- [ ] Ctrl+C, `go_away` or a server close exits cleanly and prints `[summary]`

Note: T01 declares no tools, so when the system prompt asks for `search_knowledge` the agent can only ask for a service ID or say it will check. T03 adds the tool.
