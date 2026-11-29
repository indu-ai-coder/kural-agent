# Day-1 Live API spike

Throwaway code to prove that Gemini Live native audio on Vertex AI understands Tamil, Tanglish and English (also in street noise) and to measure latency honestly. Results go into `docs/spike-report.md`. Nothing here is imported by the relay.

| File | Purpose |
|---|---|
| `live_cli.py` | T01: mic → Gemini Live → speaker, transcripts, TTFA per turn |
| `audio_io.py` | Mic capture (16 kHz PCM16 mono, 20 ms frames), 24 kHz playback with instant flush, local RMS VAD |
| `audio/` | Your test clips + noise file (gitignored, not committed) |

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

### How TTFA is measured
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
