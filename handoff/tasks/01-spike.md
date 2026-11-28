# Day 1 (Mon 23 Nov): spike and GATE

The spike code is throwaway-quality but must be **honest about measurements**. Real Vertex AI calls are allowed in `spike/`.

---
## T01 · V-1 · Live CLI: mic → Gemini Live (Vertex) → speaker

**Context:** Kural needs Gemini Live native audio on Vertex AI to understand Tamil/Tanglish in noise. Today we prove it. Config via `kural.shared.config`. See `docs/api.md §2` for the indicative SDK config (check field names against the installed `google-genai` version and correct them in docs/api.md if they differ).

**Goal:** `uv run python spike/live_cli.py --mode mic` lets me talk to the model and hear replies, with transcripts printed.

**Files:** `spike/live_cli.py`, `spike/audio_io.py` (sounddevice or pyaudio capture at 16 kHz PCM16 mono in 20 ms frames; playback at 24 kHz), `spike/README.md` (setup incl. `gcloud auth application-default login`). Add `sounddevice` as an **optional** dependency group `spike`.

**Behaviour**
- `genai.Client(vertexai=True, project=..., location=GOOGLE_CLOUD_LOCATION)`, `client.aio.live.connect(model=LIVE_MODEL_ID, config=...)` with AUDIO response, input + output transcription, `prompts.load("live_system")`, automatic VAD with `VAD_SILENCE_MS`.
- Concurrent tasks: send mic frames; receive loop printing `USER:` / `AGENT:` transcripts; play audio chunks; on `server_content.interrupted` **clear the playback queue immediately**.
- `--model` flag overrides `LIVE_MODEL_ID` (we compare two models).
- Print time from local end-of-speech (simple RMS energy VAD on the mic, threshold configurable) to the first audio chunk received, as `TTFA_MS=<n>`.

**Acceptance:** Tamil in, spoken Tamil out; transcripts printed; interrupting mid-reply stops playback; TTFA printed per turn.

**Tests:** none (spike). Add a short `spike/README.md` test checklist.

**Do not:** put keys in code; build any web or relay parts yet.

---
## T02 · V-2 · Replay mode with noise mixing and CSV logging

**Context:** T01 exists. For a fair model comparison we need repeatable inputs: WAV clips in `spike/audio/` plus noise files.

**Goal:** `uv run python spike/live_cli.py --mode replay --audio spike/audio --noise spike/audio/noise_street.wav --snr 10 --model <id>` streams each clip in real time (20 ms frames, real-time pacing), then about 1.5 s of silence, records the agent's audio and transcript, and writes `spike/out/<model>_<timestamp>.csv`.

**Files:** extend `spike/live_cli.py`; `spike/replay.py`; `spike/mix.py` (numpy mixing at a target SNR; or call `scripts/mix_noise.sh`).

**CSV columns:** `clip, lang, noise, snr_db, model, user_transcript, agent_transcript, ttfa_ms, tool_calls, turn_ms, error`. Save agent audio to `spike/out/audio/<clip>_<model>.wav` for human listening.

**Acceptance:** one command produces the CSV for all 10 clips × {quiet, noisy}; results are reproducible within normal variance.

**Do not:** speed up the audio (real-time pacing matters for VAD and latency).

---
## T03 · V-3 + V-4 · Dummy tool cycle and barge-in measurement

**Context:** T01/T02 exist. We must prove function calling works inside a Live audio session, and measure barge-in.

**Goal**
1. Register `search_knowledge` from `contracts/tools.json` (only that one). When called, log the args (`query_original`, `query_en`) and return canned results: three chunks for the S01 hero scenario (SOP-FTTH-07 EN safety + LOS checks, the Tamil NOC night-shift chat about cabinet CAB-C14, ticket TKT-5521). Hard-code them in `spike/canned.py`, following `data/spec/scenarios.example.yaml`.
2. Measure **tool latency** (tool_call received → tool_response sent) and **post-tool TTFA** (tool_response sent → first audio).
3. `--mode bargein`: play a long question, start a second clip 1.5 s into the agent's reply, measure `interrupted` event time → playback cleared (ms). Repeat 5 times; print p50.

**Files:** `spike/canned.py`, extend `spike/live_cli.py`.

**Acceptance:** the hero clip triggers `search_knowledge` with a sensible `query_en`; the agent answers in Tamil/Tanglish using the canned facts and mentions a source; barge-in p50 printed.

**Then (human):** fill `docs/spike-report.md` from the CSVs, listen to the audio, apply the gate. Add a prompt-log entry recording how `query_en` looked (this is prompt-evolution evidence for the tool description).

**Do not:** build the real retriever here.
