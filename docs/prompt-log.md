# Prompt Log

How prompts evolved: runtime prompts (`/prompts`) and Claude Code task prompts (`/handoff/tasks`). Claude Code appends an entry after every task (see CLAUDE.md §10). Stage 7 uses this file to build the Prompt Evolution log.

## Format
```
### <YYYY-MM-DD HH:MM IST> · <Task ID> · <short title>
- Prompt given (excerpt, max 10 lines):
- What I (Claude Code) did:
- Key decisions + why:
- Changed vs previous version:
- Measured effect:
- Human review needed on:
```

## Key prompts to track (v1 → final)
| Prompt | File | v1 date | Current | What to measure |
|---|---|---|---|---|
| Live system instruction | prompts/live_system_v*.md | 2026-11-25 | v2 (telecom) | language match, grounded %, unconfirmed writes, avg reply length |
| `search_knowledge` tool description | contracts/tools.json | 2026-11-23 | v2.0.0 (telecom) | query_en quality, Recall@5 |
| Corpus generator | prompts/corpus_generator_v*.md | 2026-11-23 | v2 (telecom) | review edits per file, Tamil naturalness |
| Chunk enricher | prompts/chunk_enricher_v*.md | 2026-11-24 | v2 (telecom) | Recall@5 for English queries on Tamil chunks |
| Eval judge | prompts/eval_judge_v*.md | 2026-11-27 | v2 (telecom) | agreement with human spot-checks |

---

## Entries

### 2026-11-22 · Stages 1–6 · Design with Claude (coach)
- Prompt given (excerpt): project instructions "Principal GenAI Solution Architect … work in stages and stop at each gate".
- What happened: requirements (33 rows incl. SE-1..8), Baseline v1 (Tamil/Tanglish + English, manufacturing maintenance), Option B scored 31/35, architecture, 7-day plan, this handoff package.
- Key decisions: Cloud Run relay holds the Live session; deterministic confirmation guard; dual-query retrieval; Day-1 gate.
- Human decisions: judging criteria, 1-week scope, mock→real backend, recorded demo, Tamil + English, approved Option B.

### 2026-11-28 · STAGE1-DECK · Idea-submission deck, pivot to telecom field engineers
- Prompt given (excerpt): "I need to submit the idea in attached ppt format" → "will it have unique USP" → "is wireframe really the potential screenshot?" → "why do we keep shop floor use case … telecom … field engineers … one use case to get knowledge from company document or wiki, one to raise SR, other to fix issue through calling an API — agent workflow can be proposed".
- What I (Claude Code) did: filled the organiser's 12-slide template (python-pptx, run through an ephemeral `uv --with` env; no repo dependency added). Shop-floor version: `docs/submission/Kural-Idea-Submission-v2.pptx`. Telecom version: `docs/submission/Kural-Idea-Submission-Telecom.pptx` with three use cases (Know / Raise / Fix), an agentic diagnose → fix → verify flow, a proposed 8-tool set, a wireframe aligned to the T16 UI spec, and telecom unit economics.
- Key decisions + why: target user changed to telecom field engineers (see decisions.md #21); USP rewritten around user-visible value (Tanglish voice, Tamil chats as a cited source, confirmed actions) with engineering points moved to the agent-design slide; wireframe follows T16 so the demo will match.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: n/a (all cost/ROI figures on the slides are labelled assumptions).
- Human review needed on: Team Leader Name (left blank); problem-statement wording; ROI assumptions (₹600 per repeat visit, 5-pt first-time-fix gain); the proposed telecom tools are not yet in `contracts/` — repo docs, contracts, scenarios and prompts still describe the CHN-1 plant.

### 2026-11-28 · PIVOT-REPO · Re-scope repo to telecom field engineers (Know / Raise / Fix)
- Prompt given (excerpt): "Yes, update repo" (follow-up to the telecom deck: update docs, contracts and scenarios to the telecom use case).
- What I (Claude Code) did: rewrote `contracts/tools.json` (v2.0.0, 8 tools), `tools_stretch.json`, `data-models.md`, renamed `plant-mock.openapi.yaml` → `ops-mock.openapi.yaml` (services, diagnostics, remote fixes, van stock, SRs) and `src/kural/plant_mock/` → `ops_mock/`; WS schema 1.2.0 (`ready.backends`, new action types, `post_check`); CLAUDE.md §1–2, 4–6, 8–9; `.env.example`; architecture, roi, api, prompt-flow, tool-usage, eval-report, evidence-log, README; handoff README, tasks 00–05, mock-data spec, deploy and verification prompts; `scenarios.example.yaml` (S01 LOS→SR, S02 Wi-Fi remote fix, S03 DTH E-48, S19 unanswerable).
- Key decisions + why (decision 22): remote-fix verification is done **in code** by the guard (`diagnose` right after `execute` → `post_check`) instead of trusting the model; customers identified only by service ID (privacy); part reservation dropped (van stock is read-only); env vars renamed to match the domain (`SR_BACKEND`, `STOCK_BACKEND`, `NETOPS_BACKEND`, `OPS_MOCK_*`, `SHEETS_SR_RANGE`, `SHEETS_STOCK_RANGE`).
- Changed vs previous version: new prompt files `live_system_v2`, `corpus_generator_v2`, `chunk_enricher_v2`, `eval_judge_v2` (v1 files kept). v1 → v2 diff: plant maintenance → telecom field service; new tools and post-check rule in the Live prompt; `asset_ids` → `service_tags` + `cabinet_ids` in the enricher; judge adds `fix_reported_honestly` and `privacy_ok`. `PROMPT_LIVE_SYSTEM` default → `live_system_v2`.
- Measured effect: n/a (no code yet). JSON/YAML contracts parse; WS schema validates as Draft 2020-12.
- Human review needed on: fictional operator name "Thendral Connect"; diagnostic thresholds (−27 / −30 dBm, 10 neighbours, 40% DTH signal); remote-fix list and team enum; the dates in `handoff/README.md` are from the original plan and were not changed.

### 2026-11-28 · ARCH-DIAGRAM · Numbered architecture diagram with product icons
- Prompt given (excerpt): "I want to have better architecture diagram.. with all components mentioned with corresponding logo and it has to be with step numbers".
- What I (Claude Code) did: downloaded Google's official Google Cloud icon pack (user approved; 2.2 MB zip, kept outside the repo), copied the 6 icons used into `docs/assets/icons/`; wrote `scripts/build_architecture_diagram.py` (stdlib only) that emits a self-contained `docs/assets/architecture.svg` with runtime steps 1–10 and offline step A; rendered `architecture.png` with headless Chrome; added the image and a step table to `docs/architecture.md` §4; replaced slide 7 of the telecom idea deck with the diagram.
- Key decisions + why: official icons only where Google publishes them (Cloud Run, Firestore, Vertex AI, Identity Platform, Cloud Build, Artifact Registry); Firebase Hosting, Google Sheets and Gemini drawn as generic badges instead of copying brand logos; diagram generated from code so it stays editable.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: n/a.
- Human review needed on: diagram text is small on the slide (zoom or present full-screen); check the step wording matches what the demo will show.

### 2026-11-28 · AGENT-FLOW · Branching agent workflow (intent router → Know / Raise / Fix)
- Prompt given (excerpt): "why agent workflow sequential based on the task it should bifurcate".
- What I (Claude Code) did: replaced the linear 8-step process slide (telecom deck, slide 5) with a branching workflow: Speak → intent router (Gemini Live) → three lanes (Know, Raise, Fix) with their own tool chains, a post-check decision on Fix, and chain arrows (Know "not in KB" → Raise; failed fix → Raise). Added the same flow as a Mermaid flowchart in `docs/architecture.md` §5, including the duplicate-SR branch and the guard's "no / unclear → read back again" loop.
- Key decisions + why: the routing is done by the Live model's tool choice (no extra router LLM, keeping one LLM in the hot path); guard and post-check stay deterministic in code.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: n/a.
- Human review needed on: whether the demo should show all three paths or the hero (Know → Fix → Raise chain).

### 2026-11-28 · DECK-POLISH · Sharper problem statement, detailed architecture steps
- Prompt given (excerpt): "problem statement is not attractive and architecture steps are not detailed".
- What I (Claude Code) did: rewrote the cover problem statement as a bold one-line hook ("Customer offline, engineer up a ladder, and the fix buried in an English SOP or a Tamil chat.") plus a short paragraph with the cost (10–15 min per job, repeat visits); added a new slide 8 "Step by step: what happens in one request" (table of steps 1–10, A, B with component/technology and detail); added step B (deploy) to the diagram and the docs step table. The telecom deck now has 13 slides.
- Key decisions + why: kept the diagram uncluttered and put the detail in a table next to it, so both are readable.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: n/a (10–15 min per job is still an estimate from docs/architecture.md §2).
- Human review needed on: the hook wording and the 10–15 minute figure.

### 2026-11-28 · DECK-AUDIT · Revalidate the deck against Challenge 1; INR-only economics; revenue model
- Prompt given (excerpt): "revalidate the ppt against problem statement and cost and revenue details are captured correct?" → "can we present every calculation either INR or USD without mixing?" → "Yes, apply them".
- What I (Claude Code) did: audited every slide against the brief and recomputed all cost/value numbers (arithmetic was correct). Converted the cost slide, `docs/roi.md` and the eval cost target to INR only (₹85 per US dollar, stated once). Added slide 12 "Commercial viability: revenue model and ROI" (value ≈ ₹1.25 crore/month, 12–18× running cost, illustrative ₹2,500 per engineer per month, 60–72% gross margin, pilot plan, unpriced fixed/integration costs). Requirements slide now uses the brief's sub-second latency and adds task completion, grounded answers, language match and cost per query. Slide 2 labels "Target user & setting" and "Operational friction"; slide 5 eyebrow names the action execution path; hero SR priority P2 → P1 (cabinet outage). Deck is now 14 slides.
- Key decisions + why: one currency so judges can compare cost with value; revenue model marked illustrative because pricing is a business decision.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: n/a (all economics are labelled assumptions).
- Human review needed on: the ₹2,500 price, ₹600 per repeat visit, 5-point first-time-fix gain, 10 min saved per job at ₹300/hr; the template's "Gemini Enterprise" question (we use Gemini on Vertex AI); Team Leader Name still blank.

### 2026-11-28 · POSITIONING · "Real-time, voice-to-voice AI Knowledge & Decision Agent"
- Prompt given (excerpt): "can we consider as -- real-time, voice-to-voice AI Knowledge & Decision Agent".
- What I (Claude Code) did: slide 2 title now uses the brief's exact wording; added a "Decide" bullet (path, team, priority, fix vs. SR; engineer approves every action); slide 5 router text says Gemini Live decides the path and tools and the guard decides whether an action may run; README and CLAUDE.md overview use the same phrase.
- Key decisions + why: the "decision" claim is backed by real behaviour (intent routing, team/priority choice, fix-vs-SR from diagnostics, deterministic post-check), with the human keeping the final yes.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: n/a.
- Human review needed on: none beyond the open items in the DECK-AUDIT entry.

### 2026-11-28 · T00 · Python/web project skeleton + CI
- Prompt given (excerpt): handoff/tasks/00-setup.md "Goal: a runnable, lint-clean, tested skeleton that every later task builds on" ("Start T00 here").
- What I (Claude Code) did: `pyproject.toml` (Python 3.12, deps from CLAUDE.md §3, ruff config, pytest with `live` marker skipped by default) + `uv.lock`; `kural.shared.{config,logging,prompts,firestore,models}`; package `__init__`s for relay, ops_mock, ingest, eval; 54 tests incl. contract tests (every `.env.example` key ↔ Settings field, every WS `$defs` ↔ model with matching fields/required, every tool in tools.json ↔ args model, every OpenAPI schema ↔ model); `web/` Vite + strict TypeScript + eslint + vitest; `.github/workflows/ci.yml`; `scripts/mix_noise.sh` + `mix_noise.ps1`.
- Key decisions + why: Strict models (unknown fields rejected) for inputs we control, Lenient models (unknown fields ignored) for LLM tool args and stored docs (decision 23); `Settings.export_emulator_env()` is the single sanctioned write to `os.environ` because the Firestore client only reads the process env; prompt loader accepts `2`, `v2` or `live_system_v2` so `PROMPT_LIVE_SYSTEM` works as-is.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: `uv run pytest -q` 54 passed; ruff check + format clean; web lint, 2 tests and build pass. A contract test caught `Service.open_requests` being optional in the model but required in the OpenAPI spec (fixed).
- Human review needed on: ffmpeg is not installed yet (needed from T02); `uv sync` was once blocked by Windows Smart App Control (succeeded on retry).

### 2026-11-29 08:22 IST · T01 · Live CLI: mic → Gemini Live (Vertex) → speaker
- Prompt given (excerpt): "Do task T01 from handoff/tasks/01-spike.md. Scope and schedule: handoff/PLAN-4DAY.md (Day 1). Run tests and ruff, add a prompt-log entry, commit to main, and tick T01 in PLAN-4DAY.md."
- What I (Claude Code) did: `spike/audio_io.py` (sounddevice raw streams: 16 kHz PCM16 mono mic in 20 ms frames into an asyncio queue; 24 kHz playback from a lock-guarded buffer with instant `clear()`; `EnergyVad` RMS VAD); `spike/live_cli.py` (`genai.Client(vertexai=True)`, `aio.live.connect` with AUDIO, input + output transcription, `prompts.load("live_system", PROMPT_LIVE_SYSTEM)`, automatic VAD with `VAD_SILENCE_MS`, optional voice; concurrent mic-sender and receive tasks; `USER:`/`AGENT:` lines; playback flushed on `server_content.interrupted`; `TTFA_MS=<n>` per turn and p50 summary; `--model`, `--vad-threshold`, `--vad-hangover-ms`, device flags); `spike/README.md` with setup, TTFA method and test checklist; `sounddevice` added as optional group `spike`; `docs/api.md §2` corrected against google-genai 3.6.1 (`settings.prompt_live_system`, `types.Modality.AUDIO`, `receive()` ends per turn, output mime `audio/pcm` 24 kHz). Also committed the earlier `.gitignore` rule for `spike/audio/*.wav` and `spike/audio/raw/`.
- Key decisions + why: decision 24 (sounddevice, no numpy; TTFA from last voiced frame). TTFA is taken on arrival of the first chunk, before the playback buffer, so device output latency is excluded and stated in the README. Default local VAD threshold 400 RMS after measuring a room noise floor of ~31 on the dev laptop.
- Changed vs previous version: no runtime prompt changed (uses live_system_v2).
- Measured effect: one real Vertex AI smoke test (text input, `gemini-live-2.5-flash-native-audio`, us-central1): connect 6.2 s (first call, includes auth); first audio 920 ms after the text was sent; reply in Tamil: "வணக்கம். சர்வீஸ் ஐடி சொல்லுங்க, செக் பண்ணலாம்." Mic check: 49 frames/s of 640 bytes; playback flush OK. `uv run pytest -q` 54 passed; ruff check + format clean. Spoken mic → speaker round trip, barge-in and TTFA per turn **not yet verified by a human**.
- Human review needed on: run the `spike/README.md` checklist with headphones (Tamil speech in → Tamil speech out, interruption, TTFA values) and tune `--vad-threshold`; the live_system_v2 prompt asks for tools that T01 doesn't declare, so replies will ask for a service ID until T03.

### 2026-11-29 11:46 IST · T01-fix · Spike CLI fixes from the first mic run; finding: invented service status
- Prompt given (excerpt): "Fix spike/live_cli.py from the first mic run: (1) auto-calibrate the local VAD threshold to max(--vad-threshold, 3× the noise floor measured in the first 1 s) and print it; (2) on go_away or when the session closes (ConnectionClosedOK / APIError 1000), stop the TaskGroup cleanly and print the summary with no traceback; (3) print the go_away time_left in seconds. Add unit tests for the threshold calculation … add a prompt-log entry noting the "invented service status" finding, and commit."
- What I (Claude Code) did: new `spike/helpers.py` (no audio deps): `noise_floor` (median of 50 × 20 ms frame RMS), `calibrated_threshold` = max(minimum, 3 × floor), `duration_seconds` ("12.5s" → 12.5), `is_clean_close` (websockets `ConnectionClosedOK` or `APIError` code 1000). `live_cli.py`: calibrates and prints the threshold after 1 s; `go_away` prints `time_left` in seconds and raises `SessionEnded`; clean closes in the send or receive task raise `SessionEnded`, caught with `except*` around the TaskGroup, so the summary prints with no traceback (other errors still show a traceback). Calibration message is ASCII so it prints even without UTF-8 console setup. 23 tests in `tests/spike/test_helpers.py`.
- Key decisions + why: median rather than mean for the floor, so a word spoken in the first second doesn't push the threshold up; `go_away` ends the run straight away (as asked) instead of trying to resume, because session resumption belongs to the relay (T10/T21), not the spike.
- **Finding (first mic run): invented service status.** Given a service ID, the Live model (`gemini-live-2.5-flash-native-audio`, live_system_v2, **no tools declared in T01**) described a status for the service as if it had checked it. That breaks the prompt's strict grounding rule ("network, device and procedure facts … must come from tool results"). A prompt rule alone does not stop the model inventing facts when it can't call a tool. Follow-ups: (a) T03 declares the tools, so re-test the same utterance and check that it calls `get_service`/`search_knowledge` instead of answering; (b) if it still invents facts, propose `live_system_v3` with an explicit "if you can't run a check, say so and don't describe status" line, and log the eval effect; (c) add this as a grounding/hallucination case in the T22 voice eval.
- Changed vs previous version: no runtime prompt changed (still live_system_v2).
- Measured effect: `uv run pytest -q` 77 passed (54 + 23 new); ruff check + format clean. Simulated shutdown with a fake session: APIError 1000 → "[live] session ended: connection closed by server" + summary; go_away "12.5s" → "time_left=12.5 s" + summary; no traceback in either case.
- Human review needed on: the exact utterance and the invented status from the run (add both to `docs/spike-report.md`); check the auto-calibrated threshold in a noisy room.

### 2026-11-29 12:55 IST · T01-fix2 · No TTFA samples on the laptop mic; findings from mic run 1
- Prompt given (excerpt): pasted terminal log of the first full mic run (old build, before 01fccb0), ending in "[summary] no TTFA samples" and an APIError 1000 traceback.
- What I (Claude Code) did: lowered the default local VAD minimum from 400 to 150 (auto-calibration still raises it to 3x the floor in noise); TTFA is now measured once per reply (first audio chunk after turn_complete/interrupted); if no local end of speech was seen, the CLI prints "[turn n] no TTFA … peak mic RMS X < threshold Y" so you can tune the threshold; each TTFA line shows the peak mic RMS. The traceback was already fixed by 01fccb0 (that run was on the older code).
- Key decisions + why: with a noise floor of ~31, speech on the built-in mic array stayed under 400, so the local VAD never fired; a lower minimum plus calibration covers both quiet rooms and noise.
- Changed vs previous version: no runtime prompt changed (live_system_v2).
- Measured effect: simulated session: quiet speech (RMS 120) → "no TTFA … peak 120 < 150"; loud speech (RMS 2000) → one TTFA_MS per reply. pytest 77 passed; ruff clean.
- Findings from run 1 (for docs/spike-report.md):
  - **Grounding (again):** with no tools declared the model claimed actions and results: "SVC-88107-க்கு டயக்னாஸ்டிக்ஸ் ரன் பண்றேன்", "Anna Nagar-la major outage எதுவும் இல்லை", "SVC-88107-க்கு இப்போ LOS ஸ்டேட்டஸ் ஆக்டிவா இருக்கு", and offered to create an SR. Confirms the T01-fix finding; re-test after T03.
  - **Wrong script once:** "service ID" → reply started in Malayalam script ("സർവീസ് ഐഡി"). Watch for it in T02; candidate for a live_system_v3 line ("always Tamil script, never Malayalam").
  - **Input transcripts are noisy:** "customer ke internet 24 hours open the", "A. A. K. M.", "y, O, S 1.76 x ^ 6Y", "SWC88107", "Create an assert" (= create an SR). The model's replies show it often understood more than the transcript (it answered about LOS red light), so judge understanding by the reply, not only by the USER: line.
  - Language matching worked for English → English and Tanglish/Tamil → Tamil; two barge-ins cleared playback (791 ms and 2538 ms of audio dropped); go_away came with 57 s left.
  - Repeated "Can you listen?" turns match the "sometimes not listening" report; likely low mic level or speaker echo (headphones were advised).
- Human review needed on: re-run with headphones on the new build and check that TTFA_MS appears per turn; copy these findings into docs/spike-report.md.

### 2026-11-30 IST · SCN · 10 field scenarios → data/spec/scenarios.yaml
- Prompt given (excerpt): "help me to draft 10 field scenarios following data/spec/scenarios.example.yaml. in word file once i review and modify we can create data/spec/scenarios.yaml" … "reviewing is mandatory or can we move ahead with next step?" … "yes.. create"
- What I (Claude, desktop coach session) did: drafted 10 scenarios from the example, `handoff/mock-data-spec.md` and the tool enums in `contracts/tools.json`; wrote them to `data/spec/Kural-Field-Scenarios-Draft.docx` (coverage table, open questions, one page per scenario with source facts and a reviewer box); then wrote `data/spec/scenarios.yaml` in the example's format, adding `area`, `cabinet_id`, `expected_behaviour`, `ta_note` on tickets, and `follow_up` / stock `fallback` for S05.
- Key decisions + why: decision 25. Kept S01–S03 and the unanswerable case from the example so the hero flow stays stable; added cases that test the hard rules (failed post-check S05, one cabinet SR S06, Tamil-only tip for an English question S07, reboot vs LOS S08, safety override in wind S09).
- Changed vs previous version: no runtime prompt changed.
- Measured effect: YAML check (PyYAML) passed: 10 scenarios, 4/3/3 use cases, 4 ta / 4 tanglish / 2 en, all service IDs in SVC-88101..88130, answer_needs == documents, team/priority/action values within the tools.json enums, every answerable scenario has ≥ 2 sources and at least one in another language.
- Human review needed on: naturalness of the Tamil/Tanglish sample questions; realism of S01, S02, S05 (demo scenarios); the seed assumptions in decision 25 before T04a. Human accepted the draft without a full review to save time; corrections are a YAML edit before T04b.

### 2026-12-01 08:45 IST · T02 · Replay mode with noise mixing and CSV logging
- Prompt given (excerpt): "Do T02 then T03 from handoff/tasks/01-spike.md. Support --model so I can run both gemini-live-2.5-flash-native-audio and gemini-3.8-live. Run pytest + ruff, add prompt-log entries, commit each task to main, tick them in PLAN-4DAY.md."
- What I (Claude Code) did: `--mode replay` in `spike/live_cli.py`. New `spike/replay.py`: each clip × {quiet, noisy} in a fresh session; real-time 20 ms frames, 1.5 s tail silence, then silence until the reply ends; `TurnRecorder` (false starts, final reply, tool calls); CSV + agent audio per turn. New `spike/mix.py`: WAV I/O, deterministic noise offsets, pure-Python SNR mixing (no numpy). New `spike/session.py`: shared Live config + `Variant` knobs (`--thinking-budget`, `--start/--end-sensitivity`, `--silence-ms`). `spike/helpers.py`: speech bounds, mixing, `PcmBuffer`. `audio_io.Player` now uses `PcmBuffer`. 27 new tests (`tests/spike/test_audio_helpers.py`, `test_replay.py`). Also corrected three earlier prompt-log times: Git Bash `TZ=Asia/Kolkata` had silently printed UTC.
- Key decisions + why (decision 26): fresh session per clip, for repeatable runs; TTFA = first audio of the **final** reply − last voiced frame *sent*, with replies the server starts during a pause in the question and then cuts off counted as `false_starts`. Speech end uses 10× the clip's quietest-10% level, because the Day-1 median rule marked it ~0.7 s early. SNR uses whole-clip RMS, like `scripts/mix_noise.sh`. Extra CSV columns: `variant, false_starts, speech_end_ms, tool_ms, post_tool_ttfa_ms, connect_ms`. Audio file names include the noise condition, so quiet and noisy runs don't overwrite each other.
- Changed vs previous version: no runtime prompt changed (live_system_v2). No tools declared in T02 runs.
- Measured effect (us-central1, VAD 500 ms, 10 clips × quiet/street @10 dB, 1 run each; CSVs in spike/out/, gitignored):
  | Model | quiet TTFA p50 | street TTFA p50 | turn_ms p50 (q/s) | errors | tool calls |
  |---|---|---|---|---|---|
  | gemini-live-2.5-flash-native-audio | 1831 ms (n=9) | 1758 ms (n=10) | 3403 / 3022 | 1 (05_ta quiet: no reply in 30 s) | 0 |
  | gemini-3.8-live | 1284 ms (n=9) | 1262 ms (n=10) | 5085 / 4900 | 1 (01_ta quiet: 1006 abnormal closure) | 6 turns, all to **undeclared** tools |
  - Noise (10 dB street) did not hurt TTFA for either model. Reproducibility: 09_en, 2.5-flash, smoke run vs batch: 1293 vs 1226 ms quiet, 917 vs 987 ms street.
  - **2.5-flash:** user transcripts in noise often come out in the wrong script ("hoy en día…", Hindi script for 04/05_ta), but replies are mostly on topic. **Invents results in almost every turn** ("-28 dBm", "no open SR on CAB-C14", "remote restart complete"). Answers English questions in Tamil script (09_en, 10_en).
  - **3.8-live:** much cleaner input transcripts (Tamil script, "SVC 88213"), even in noise. Far fewer invented facts ("Service ID sollunga", "I cannot check open SRs"). Calls tools that appear only in the prompt (`get_service`, `propose_service_request`, `default_api:run_diagnostics`, `default_api:search_knowledge`, note the `default_api:` prefix) and repeats the filler after each error response. Replies to Tamil-script questions in **romanised** Tanglish; English → English. Lower TTFA, but turns are longer (repeated filler).
  - 06_tanglish had 1–2 false starts on both models: pauses inside the question trigger an early reply.
  - pytest 104 passed; ruff check + format clean.
- Human review needed on: listen to `spike/out/audio/*` (voice quality, Tamil pronunciation) and mark "Understood? / Reply lang OK?" per clip in docs/spike-report.md. The `default_api:` prefix and undeclared-tool calls on 3.8-live matter for the relay dispatcher (strip the prefix; answer unknown tools with an error). Decide whether replies should be in Tamil script or romanised.

### 2026-12-01 08:51 IST · T03 · Dummy tool cycle (search_knowledge) and barge-in measurement
- Prompt given (excerpt): "Do T02 then T03 from handoff/tasks/01-spike.md. Support --model so I can run both gemini-live-2.5-flash-native-audio and gemini-3.8-live. Run pytest + ruff, add prompt-log entries, commit each task to main, tick them in PLAN-4DAY.md."
- What I (Claude Code) did: `spike/canned.py` declares **only** `search_knowledge`, loaded from `contracts/tools.json` (`FunctionDeclaration.model_validate`). It validates args with `SearchKnowledgeArgs`, prints them, and returns the three S01 chunks (SOP-FTTH-07 EN safety + LOS thresholds, the Tamil CHAT-20261118-NOC about CAB-C14, TKT-5521) as a `SearchKnowledgeResult`; any other tool name gets an error result; the `default_api:` prefix is stripped. Tools are declared in every mode (`--no-tools` = T02 baseline); mic mode answers tool calls and prints tool_ms and post-tool TTFA. New `spike/bargein.py` (`--mode bargein`, 5 reps): fresh session, stream the long clip, barge in with a second clip once the answer has played 1.5 s (counted from post-tool audio), simulated real-time speaker, flush on `interrupted`. Fixed post-tool TTFA to measure from the *last* tool response (a two-call turn had produced −3003 ms; rerun below). 11 new tests (115 total).
- Key decisions + why (decision 27): measure barge-in as *barge speech onset sent → server `interrupted`* (stop_ms), plus local flush (clear_ms), because the local flush is always ~0 ms and onset → interrupted is what the engineer hears. Record `reply_done` when the server had already finished generating, because then no `interrupted` arrives at all.
- **How `query_en` looked (tool-description evidence):** every hero call produced a sensible English rewrite. 2.5-flash: `"FTTH ONT LOS red light customer offline troubleshooting"` (02_ta, quiet and street, with `service_id='SVC-88107'`), `"FTTH ONT LOS red light troubleshooting steps"`, `"troubleshoot customer offline due to LOS"`, once `"what is ONT?"`. 3.8-live: `"FTTH ONT LOS red light customer offline troubleshooting"` (with SVC-88107), `"ONT LOS red light troubleshooting steps"`. `query_original` kept Tamil script for Tamil questions and the mixed form for Tanglish (`'ONT la LOS red light'`). Note: the most common `query_en` is almost word-for-word the example in the tool description (`'FTTH ONT LOS red light customer offline troubleshooting'`), so the model may be copying the example. Watch for this in T07 recall with other scenarios; if it happens there, use a neutral example in the tool description.
- Changed vs previous version: no runtime prompt changed (live_system_v2). Tool description unchanged (contracts/tools.json).
- Measured effect (us-central1, VAD 500 ms, canned tool):
  | | 2.5-flash-native-audio | 3.8-live | target |
  |---|---|---|---|
  | Hero clips call `search_knowledge` | 6/6 turns | 4/4 turns | yes |
  | Answer uses canned facts + names a source | yes ("SOP படி", CAB-C14 splitter alarm, safety line first) | yes ("SOP padi", ladder safety, "C-14 கேபினட் splitter") | yes |
  | tool_ms (canned) | 0.1–3.8 ms | 0.1–2.4 ms | n/a |
  | post-tool TTFA | 948, 958, 1049, 977, 940 ms | 828, 963, 1031, 3569 ms | — |
  | Barge-in stop_ms p50 | **553 ms** (4/5; 1 rep the reply had already finished) | **481 ms** (5/5) | < 500 |
  | Audio queued at barge-in | 6.4–7.0 s | 0.06–0.32 s | — |
  - 2.5-flash generates audio much faster than real time (6+ s buffered after 1.5 s of playback), so the client must flush. 3.8-live streams close to real time.
  - Both still call tools that appear only in the prompt (`run_diagnostics` with service_id "unknown"/"", `get_open_requests`). The error result was handled gracefully.
  - One 2.5-flash quiet row from the first run has TTFA −882 ms: the model began its reply (and the tool call) during a pause inside the question, before the clip's speech ended, and was not cut off. That's a real behaviour (the question was answered early), not a clock error.
  - pytest 115 passed; ruff check + format clean.
- Human review needed on: listen to the barge-in behaviour and hero answers (`spike/out/audio/06_tanglish_*`); fill the Feature checks table in docs/spike-report.md (barge-in, tool round trip, TTFA) and apply the gate. Model choice: 3.8-live is faster, meets the barge-in target, invents fewer facts and transcribes better, but replies in romanised Tanglish to Tamil script and has longer turns. 2.5-flash is GA and replies in Tamil script, but invents results without tools and misses the barge-in target slightly.

### 2026-12-01 IST · GATE · Spike report filled; model decision
- Prompt given (excerpt): "check the current status and here is the final gate decision given in vscode … On these numbers 3.8-live is ahead on latency, interruption, grounding and hearing." … "Yes, fill it in"
- What I (Claude, desktop coach session) did: read the T02/T03 CSVs in `spike/out/` (20 replay turns and 5 barge-ins per model, plus tool runs) and filled `docs/spike-report.md`: setup, a 40-row results matrix (TTFA from the CSVs; Understood / Reply-language marked **provisionally** from the transcripts), feature checks, the PASS decision and follow-ups. Decision 28; ticked the gate, ffmpeg and clip rows in PLAN-4DAY.md.
- Key decisions + why: gemini-3.8-live (decision 28). Accepted romanised Tanglish replies for now; `live_system_v3` will ask for the engineer's script and a single filler.
- Changed vs previous version: no runtime prompt changed yet (live_system_v2); v3 is a follow-up.
- Measured effect: 3.8-live vs 2.5-flash: TTFA p50 1284/1262 ms vs 1764/1764 ms (quiet/street); barge-in p50 481 ms (5/5) vs ~553 ms (4/5); understood in noise 10/10 vs 8/10 (provisional); invented facts 0 vs 4; English questions answered in English by 3.8-live, in Tamil by 2.5-flash.
- Human review needed on: listen to `spike/out/audio/` and confirm the provisional Y/N marks and score Tamil voice quality (1–5); confirm the romanised-reply trade-off.

### 2026-12-01 10:24 IST · P-1 · live_system_v2 → v3 (fillers, answer first, script, certainty)
- Prompt given (excerpt): "Create prompts/live_system_v3.md from v2 (keep v2): remove the fixed filler; allow one short, varied acknowledgement only when a tool call will take noticeable time, never repeated in a turn; start with the answer when possible; reply in the engineer's language and script; sound certain only when a tool result supports it. Set PROMPT_LIVE_SYSTEM=live_system_v3 and LIVE_MODEL_ID=gemini-3.8-live in .env.example. Re-run T02 replay on gemini-3.8-live with LIVE_VOICE_NAME=Kore, then Aoede, saving audio per voice. Log v2 → v3 …"
- What I (Claude Code) did: new `prompts/live_system_v3.md` (v2 kept). `.env.example` and the `Settings` defaults now use `LIVE_MODEL_ID=gemini-3.8-live` (gate decision 28) and `PROMPT_LIVE_SYSTEM=live_system_v3`. Replay CSVs and file names now carry `prompt` and `voice` (`<model>_v3_kore_<ts>.csv`, `<clip>_<noise>_<model>_v3_kore.wav`). New `spike/compare.py`: before/after table counting acknowledgement *sentences*, repeats, acks with no tool call, and reply script vs clip language. The spike now strips any `<namespace>:` tool prefix (new ones seen: `thinker:`, `thendral_connect:`); docs/api.md §2 updated. 18 new tests (133 total). Your local `.env` is unchanged: the runs set the values as environment variables.
- Key decisions + why: the T02 rerun uses `--no-tools`, the exact conditions of the v2 baseline (`gemini-3.8-live_20261201-081121.csv`, default voice), so the before/after is like-for-like. A small hero run with `search_knowledge` (06_tanglish + 02_ta, quiet/street) checks the "ack only before a slow tool" rule against the T03 v2 tool run. Script rule used for scoring: ta → Tamil script, en → no Tamil script, tanglish → English letters.
- Changed vs previous version (v2 → v3 diff summary):
  - Removed "If you are about to use a tool, first say a very short filler … 'Oru nimisham, check panren.'"
  - Added: one short, *varied* acknowledgement only before a slow tool call, at most once per turn, never after a tool result or when the answer is ready.
  - Added "Start with the answer whenever you can".
  - The Language section became "Language and script": Tamil → Tamil script, Tanglish → English letters, English → English only, no mixed scripts.
  - Added "Sound certain only when a tool result supports it" (say "Innum check pannala" / "I couldn't check" otherwise).
  - Added "Never say tool or function names out loud" (v2 runs had "run_diagnostics called").
- Measured effect (gemini-3.8-live, us-central1, VAD 500 ms, 10 clips × quiet/street @10 dB, 1 run each; `uv run python spike/compare.py …`):
  | Run (no tools) | Turns OK | TTFA p50 quiet / street | Ack sentences | Turns with ack | Repeated in a turn | Opens with ack | Script match |
  |---|---|---|---|---|---|---|---|
  | v2, default voice (before) | 19/20 | 1284 / 1262 ms | **28** | 18/19 | **8** | 17 | **10/19** |
  | v3, Kore | 19/20 | 1379 / 1759 ms | **12** | 8/19 | **2** | 8 | **17/19** |
  | v3, Aoede | 19/20 | 1384 / 1268 ms | **18** | 11/19 | **4** | 11 | **17/19** |

  | Hero with `search_knowledge` (4 turns each) | Turns with ack | Repeated | Script match | turn_ms p50 quiet / street |
  |---|---|---|---|---|
  | v2, default voice (T03) | 2/4 | 0 | 3/4 | 11.5 / 10.8 s |
  | v3, Kore | 1/4 | 0 | 3/4 | 5.2 / 11.3 s |
  | v3, Aoede | 0/4 | 0 | 4/4 | 12.0 / 9.2 s |
  - **Fillers:** down 57% with Kore (28 → 12 sentences) and 36% with Aoede (28 → 18). The fixed "Oru nimisham, check panren" is gone; v3 says "பார்க்கிறேன்.", "Checking that now.", "Seri, check pannuren." instead. Every repeat left in v3 is a turn where the model called a tool it was **not given** (this run declares none) and got an error each time ("பார்க்கிறேன்.பார்க்கிறேன்.பார்க்கிறேன்." with `thinker:get_service`). With the real tool declared, no turn repeated. The counter also flags "Service ID sollunga, check pannuren" ("tell me the ID and I'll check"), which is a request rather than a filler, so the v3 numbers are slightly pessimistic.
  - **Script:** 10/19 → 17/19. Tamil now comes back in Tamil script and English in English ("I haven't checked the van stock yet."). Both misses are `06_tanglish` answered in Tamil script.
  - **Certainty:** v3 says what it couldn't check ("I couldn't check for open SRs right now", "Van la stock yevlo irukku nu naan check panna mudiyaadhu"). Two turns turned a failed tool call into "system/server is down", and one said "சரி, நான் அதை உறுதிப்படுத்துகிறேன்" ("OK, I'll confirm it") to a bare "confirm" with nothing proposed.
  - **TTFA:** no gain from v3. Quiet p50 +95/+100 ms (Kore/Aoede); street +497 ms with Kore, +6 ms with Aoede. With one run per clip and a min–max of 353–2405 ms, these differences are inside run-to-run variance; repeat runs are needed before reading anything into the Kore street number.
  - **New regression to review:** with Tamil script requested, Tamil replies became more formal and written-style ("மன்னிக்கவும், … தயவுசெய்து Service ID சொல்ல முடியுமா?") despite the "everyday spoken Tamil" line.
  - Errors: Kore street 05_ta got a `go_away` (30 s left) right after connecting; Aoede street 07_tanglish got no reply within 30 s.
  - pytest 133 passed; ruff check + format clean.
- Human review needed on: **listen** to `spike/out/audio/*_v3_kore.wav` vs `*_v3_aoede.wav` and pick the voice (Tamil pronunciation, clarity in noise). Kore had fewer fillers in these runs, but n is small. Also decide whether the formal Tamil is acceptable or needs a v4 line (e.g. "spoken Chennai Tamil: 'sollunga', not 'tayavuseydhu … mudiyumaa'"). Set `LIVE_MODEL_ID` / `PROMPT_LIVE_SYSTEM` / `LIVE_VOICE_NAME` in your own `.env`.

### 2026-12-01 23:22 IST · T04a · Deterministic seed (services, line state, van stock, diag rules)
- Prompt given (excerpt): "Yes, turn on delete protection. Then do T04a, T08 and T09 from handoff/tasks using data/spec/scenarios.yaml and decision 25. Keep the NetworkOpsAdapter interface exactly as in contracts/data-models.md (a TR-369/USP adapter comes later as NETOPS_BACKEND=usp). Run pytest + ruff, add a prompt-log entry per task, commit each to main, tick them in PLAN-4DAY.md."
- What I (Claude Code) did: turned on Firestore delete protection for `(default)` (us-central1). New `src/kural/ingest/seed_data.py` (pure Python, no LLM) and `generate.py --seed`, which writes `data/seed/{services,line_state,van_stock,diag_rules}.json`. 30 services: 22 FTTH `SVC-88101..88122` on CAB-C11..C16 using decision 25's area map, and 8 DTH `SVC-88123..88130` with no cabinet. Cabinet sizes come from the scenario root causes: C14 = 9 services on the faulty splitter (S01), C16 = six customers down (S06). Both cabinets are in LOS, so the one-cabinet-SR rule has something to count. Every scenario's `diagnostics.expect` is written into its line state; S05's and S08's `post_check` values become `after` hints, so ops-mock's remote fix produces exactly the scenario outcome (S05: E-16 stays after a successful resync). 40 van-stock rows over VAN-07/11/15 + STORE-CHS, 4 at qty 0, with lead times; every `stock_check` (incl. S05's STORE-CHS 1-day fallback) is asserted at build time. 16 tests in `tests/ingest/test_seed_data.py`, including one that fails if the committed JSON is stale.
- Key decisions + why: decision 29 (contract changes the scenarios need, approved by the human before implementation): `Service.cabinet_id` nullable for DTH; wifi `mesh_backhaul` + flag `weak_backhaul`; DTH flag `stb_fault`; flag rules and remote-fix effects written into data-models §1; `after` hints and `mock_counters` documented. OpenAPI 2.0.0 → 2.1.0. Decision 30: `pyyaml` declared as a direct dependency (human approved; it was only present via `uvicorn[standard]`). The generator checks the spec rather than patching it: a scenario whose area, cabinet or stock doesn't fit the seed raises an error.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: seed = services 30 (ftth 22, dth 8), cabinets {C11: 2, C12: 2, C13: 2, C14: 9, C15: 1, C16: 6}, line state ont_status {los 15, online 6, offline 1}, 2 after-hints, stock 40 rows (4 at 0). pytest 147 passed; ruff check + format clean.
- Human review needed on: the cabinet sizes (9 on C14, 6 on C16) and LOS for every service on those cabinets; plan names ("Fibre 100/300/500", "DTH HD Basic/Plus") and the parts catalogue (fictional, generic names).

### 2026-12-01 23:34 IST · T08 · ops-mock service (field-ops systems) + scripts/seed.py
- Prompt given (excerpt): "… Then do T04a, T08 and T09 from handoff/tasks using data/spec/scenarios.yaml and decision 25 … Run pytest + ruff, add a prompt-log entry per task, commit each to main, tick them in PLAN-4DAY.md."
- What I (Claude Code) did: `kural.ops_mock.main:app` implements exactly the contract paths. Modules:
  - `routes.py`: services with open_requests, diagnostics by scope, remote fixes, van stock, SRs, `Idempotency-Key` required on POSTs, 201 then 200 replay;
  - `diagnostics.py`: pure flags and summaries, thresholds from `diag_rules.json`, deterministic fix effects + seed `after` hints;
  - `store.py`: Firestore; SR-20001… / RA-0001… from transaction counters; idempotency docs keyed by a sha256 of scope + key;
  - `ui.py`: read-only `/ui/service-requests`, `/ui/service-requests/{id}`, `/ui/services/{id}` with before/after line state per fix, HTML-escaped, `include_in_schema=False`;
  - `seed.py` + `scripts/seed.py`: `--reset` clears SRs, actions, idempotency and counters; writing to a real database needs `--yes`.

  Also: `Dockerfile.ops_mock` + `.dockerignore`. New `kural.shared.domain` holds the action ↔ service-type map, allowed Wi-Fi channels and post-check scope, shared with the guard in T12. Tests: 32 pure tests (`tests/ops_mock/test_diagnostics.py`: every scenario's expected diagnostics and post-check, thresholds and precedence, validation, stock search) and 28 API tests on the Firestore emulator (`test_api.py`: contract paths/methods equality, S02 congested → 5 GHz/36 → ok, reboot keeps LOS, S05 resync → `stb_fault`, idempotency, 422/404 cases, filters, UI pages, XSS escaping, reseed). New `tests/emulator.py` + fixtures: the emulator starts once per session and each test gets its own emulator project. The tests skip cleanly without gcloud/Java 25 (e.g. CI).
- Key decisions + why (decision 31): emulator per session + fresh project per test (isolation without clean-up); business rules as pure functions so CI covers them without an emulator; an SR filed for a service gets that service's cabinet, so `list_open(cabinet_id=…)` finds it (the one-cabinet-SR check in S06 needs that); remote fixes return `status: done` even when the fault stays (e.g. reboot on LOS), because verification is the guard's post-check, not the action's result. Installed Temurin JDK 25 with winget (human approved): the current Firestore emulator refuses Java 21.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: pytest 207 passed (60 new: 32 pure + 28 emulator, emulator suite ~7 s); ruff clean. Smoke run of the real app (scripts/seed.py --reset → uvicorn → HTTP): seeded 30/30/40 docs, S02 diagnostics "Wi-Fi 2.4 GHz channel 6 congested (14 neighbours)", SR-20001 created with its /ui deep link, OpenAPI version 2.1.0. `docker build` not run: Docker Desktop's engine wasn't running (Cloud Build builds it in T17).
- Human review needed on: open a **new** terminal so JDK 25 is first on PATH (needed for `uv run pytest` to run the emulator tests locally); look at `/ui/services/SVC-88112` after a fix (demo-video candidate); the real Firestore is not seeded yet (`uv run python scripts/seed.py --reset --yes` when you want it).

### 2026-12-01 23:38 IST · T09 · Adapter interfaces + mock adapters + contract test suite
- Prompt given (excerpt): "… Keep the NetworkOpsAdapter interface exactly as in contracts/data-models.md (a TR-369/USP adapter comes later as NETOPS_BACKEND=usp). Run pytest + ruff, add a prompt-log entry per task, commit each to main, tick them in PLAN-4DAY.md."
- What I (Claude Code) did:
  - `src/kural/relay/adapters/base.py`: the three `runtime_checkable` Protocols exactly as contracts §3, plus `AdapterError(code, message)` with codes not_found / conflict / validation / unavailable.
  - `mock.py`: `OpsMockClient` sends a Google ID token for audience OPS_MOCK_URL (skipped on localhost, fetched off the event loop, cached 45 min); timeout `ADAPTER_TIMEOUT_S`; one retry on 5xx or a timeout/connection error (POSTs are safe to retry thanks to Idempotency-Key); HTTP status → AdapterError code mapping. Also `MockServiceRequestAdapter`, `MockStockAdapter` and `MockNetworkOpsAdapter`.
  - `factory.py`: picks by SR_BACKEND / STOCK_BACKEND / NETOPS_BACKEND; `sheets` raises NotImplementedError until T19.
  - Reusable `tests/adapters/contract.py`: the three contract classes from the task spec, plus Protocol isinstance checks and "execute changes the next diagnostics".
  - `test_mock_contract.py`: runs the suite through ops-mock in-process on the Firestore emulator.
  - `test_mock_http.py`: retries, error mapping, auth header, path escaping, token cache, factory config, and a guard that nothing in `kural.relay` outside `adapters/` imports httpx.
  - New config `ADAPTER_TIMEOUT_S` (default 3) in Settings, `.env.example` and CLAUDE.md §6.
- Key decisions + why (decision 32): `NetworkOpsAdapter.execute` gains an explicit `service_id` first argument (human chose this). The contract's `RemoteActionCreate` has no service ID (the REST API carries it in the path), so as written the adapter couldn't know which service to fix. The rest of the interface is unchanged, and a future `NETOPS_BACKEND=usp` adapter maps service_id → device behind the same Protocol. The adapter timeout is config, not a literal (CLAUDE.md §7).
- Changed vs previous version: no runtime prompt changed.
- Measured effect: contract suite 16/16 green against the mock on the emulator; 15 HTTP-behaviour tests; pytest 238 passed with the emulator (195 passed + 43 skipped without it, as on CI); ruff clean.
- Human review needed on: nothing blocking. When the relay is deployed (T17), its service account needs `roles/run.invoker` on ops-mock for the ID-token calls.

### 2026-12-02 08:09 IST · T04b · Corpus generation (43 docs) + corpus_generator_v2 → v3
- Prompt given (excerpt): "Do T04b (corpus generation, ~40–50 docs) from handoff/tasks using data/spec/scenarios.yaml. Run pytest + ruff, prompt-log entry, commit and push to main, tick it in PLAN-4DAY.md."
- What I (Claude Code) did: `kural.ingest.generate` now writes the knowledge corpus (default; `--seed` stays for T04a).
  - `corpus_spec.py`: one spec per document, with facts merged across scenarios, plus 21 fixed distractor briefs. Service tags, cabinets, scenario IDs, chat dates and ticket months are derived in code.
  - `corpus_docs.py`: front matter rendered in the contract's key order; parse/validate; reviewed-file protection. Fact checks are strict on numbers and IDs and loose on wording; also leak detection, a pasted-English check and a Tamil-share check.
  - `corpus_gen.py`: one model call per document → JSON {title, body}, validate, retry once with the problems fed back, write. Rate limits (429/5xx) are retried with backoff and never end the batch.
  - CLI flags: `--only S01,S02`, `--dry-run` (no model calls), `--skip-valid` (only regenerate missing or failed docs), `--check` (re-validate files on disk, e.g. after a human edit).
  - 29 new tests with a fake generator (`tests/ingest/test_corpus.py`); no live calls.
  - Output: `data/corpus/` = 43 docs (sop 9, manual 6, ticket 10, chat 12, wiki 6): 22 scenario documents + 21 distractors.
- Key decisions + why:
  - Decision 33: the build-time text models moved to the **global** endpoint with new IDs. `gemini-2.5-pro` and `gemini-2.5-flash` return 404 for this project in us-central1 and global; `gemini-3.1-pro-preview` (generator, judge) and `gemini-3.8-flash` (enrich) work on `global`. New config `TEXT_MODEL_LOCATION=global`. Live and `gemini-embedding-001` stay in us-central1, checked: the embedding model is not served on global.
  - Decision 34: one call per *document*, not per scenario. The front matter is built in code, distractors are fixed briefs, and every document gets a "facts that must NOT appear" list.
  - Pilot-driven fixes: v3 first pasted the English fact into Tamil chats ("NOC night shift saw a splitter alarm on CAB-C14 at 22:40…") and dated TKT-5521 to 2023. The prompt now requires Tamil documents to state facts in Tamil and says a ticket's facts are its own incident; ticket months come from the facts; the validator rejects pasted English runs (≥ 6 words) and requires ≥ 30% Tamil script in `ta` docs.
  - Background docs must not describe a scenario's fault as resolved (the S05 chat had "new STB fitted, E-16 gone").
- Changed vs previous version (prompts/corpus_generator v2 → v3, new file; v2 kept):
  - Input is one document spec (facts merged across scenarios), not one scenario, because MAN-STB-01 (S03+S05) and SOP-DTH-02 (S03+S09) would otherwise be written twice with conflicting facts.
  - New: a `forbidden` facts list; a distractor mode (`topic`); explicit rules (Tamil facts in Tamil; tickets describe their own incident and are dated 2026; background documents never resolve a scenario; never give OLT/GEM/VLAN values, which keeps S10 unanswerable).
  - New: a `{{retry_feedback}}` section for the one retry.
  - Output: `{title, body}` instead of `[{path, content}]`.
- Measured effect: final `--check`: 43/43 valid. Runs: pilot S01 3/3 valid, but the chat had pasted English, so the prompt and validator were tightened; S01 + S05 pilot 6/6 valid, both chats needing the retry; full run stopped after 27 docs on a 429, so backoff and `--skip-valid` were added; the rerun wrote the other 16 (1 needed the retry). About 50 model calls in total. Scans: no real brands, phone numbers, emails or customer names; no OLT/GEM/VLAN text. pytest 262 passed; ruff clean.
- Human review needed on:
  - (1) Day-2 review of the Tamil chats and SOPs (set `reviewed_by` to keep your edits; run `--check` after editing). Look especially at CHAT-20261121-DTH: it uses the S05 service SVC-88126 and already concludes "STB fault", which runs ahead of the live scenario. Consider removing the service ID.
  - (2) Some English facts read stiffly where the scenario sentence was woven in nearly verbatim (e.g. TKT-5521 "same symptom on CAB-C14 in August").
  - (3) Update your local `.env`: `TEXT_MODEL_LOCATION=global`, `GENERATOR_MODEL_ID=gemini-3.1-pro-preview`, `ENRICH_MODEL_ID=gemini-3.8-flash`, `JUDGE_MODEL_ID=gemini-3.1-pro-preview`. It still names the retired 2.5 models, and env values override the new defaults.

### 2026-12-02 10:09 IST · T05 · Ingest job: chunk → enrich → embed → Firestore + vector index
- Prompt given (excerpt): "Rules for today: for every task, run pytest + ruff, add a prompt-log entry, commit to main with a conventional message, push, and tick it in handoff/PLAN-4DAY.md …" → "T05 ingest" (and "Tidy it" for the local .env).
- What I (Claude Code) did: `python -m kural.ingest.run --corpus data/corpus [--rebuild]` (same entrypoint for the Cloud Run Job, `Dockerfile.ingest`).
  - `chunkers.py`: heading sections for sop/manual/wiki, recognising `##`, bold-only and short numbered headings; sections under 40 words merged forward; over 450 tokens split with 50-token overlap. Tickets whole; chats in groups of 5–10 messages, never splitting one.
  - `enrich.py`: chunk_enricher_v2 on ENRICH_MODEL_ID (JSON). Output validated and merged with deterministic metadata: regex cabinets, unknown tags/cabinets dropped, doc tags/lang as fallback; one extra try on bad JSON.
  - `embed.py`: batched RETRIEVAL_DOCUMENT embeddings of title + text + summary_en.
  - `run.py`: `FirestoreKbStore` with Vector storage. Skips unchanged chunks by `content_hash` (one query for the whole collection); prunes stale chunks and removed docs; failures are listed, not fatal; exit 1 if any.
  - `retry.py`: the shared 429/5xx backoff, also used by corpus generation now.
  - `scripts/create_vector_index.py` (+ `.sh` twin): `--async`, skips if the index exists.
  - `content_hash` added to contracts §1 and `KbChunk`.
  - 28 new tests, including an emulator round trip and "every scenario fact lands whole inside one chunk".
  - Also tidied the local `.env` (human approved): removed duplicate 2.5 model lines; `LIVE_MODEL_ID=gemini-3.8-live`, `PROMPT_LIVE_SYSTEM=live_system_v3`.
- Key decisions + why (decision 35): section-level chunks rather than packing up to 450 tokens, because the retriever trims snippets to 120 words, so a whole fact (safety line, LOS thresholds) must sit inside one small chunk (median 88 words, max 198); cabinet IDs on chunks come from a regex as well as the model, because they drive the retriever's boost; the hash covers text, doc metadata, enrich model + prompt version and embedding model + dim, so any of those changing re-embeds.
- Changed vs previous version: no runtime prompt changed (chunk_enricher_v2 used as is).
- Measured effect: real run on `kural-agent-indu/(default)`: 43 docs → 100 chunks (sop 36, manual 22, wiki 20, chat 12, ticket 10), 100 enriched + embedded, 0 failed (enrich 137 s at concurrency 8, embed 8.1 s, total 213 s). Rerun: 100 unchanged, 0 embedded, 25 s (was 58 s before the single-query fix). Vector index `CICAgOjXh4EK` READY (flat, 768). KNN probe from the laptop:
  - Hero Tanglish query: SOP-FTTH-07 #002 / #004 / #001 in the top 6 (cos 0.75).
  - English rewrite: SOP-FTTH-07 #002 / #003 (the −27/−30 dBm chunk) / #004 (cos 0.81).
  - The Tamil NOC chat (CAB-C14) is **not** in the top 6 for either query. That is the cross-language gap T06's dual query + CAB-C14 boost has to close.
  - Cold calls from the laptop: embed 3.0 s / KNN 2.6 s; warm 0.4 s / 0.8 s. Measure in-region from Cloud Run in T06/T13.
  - pytest 290 passed; ruff clean.
- Human review needed on: when you edit corpus files in the Tamil review, re-run the ingest; only the edited chunks are re-embedded. The Docker images are not built here (Docker Desktop is off); T17 builds them with Cloud Build.

### 2026-12-02 14:25 IST · T06 · Retriever: dual query, RRF, cabinet list, diversity (cross-language evidence)
- Prompt given (excerpt): "Yes, start T06. Acceptance target: for the S01 hero question (Tamil, Tanglish and English versions), CHAT-20261118-NOC must appear in the top 5 alongside the SOP. Same for S07 (English question → Tamil chat CHAT-20261116-FLD). Try in this order and measure each step … Dual query … Cabinet/service boost … Source diversity … If the Tamil chat still misses: embed non-English chunks with their summary_en added … Record each step's effect in the prompt-log entry … Measure retrieval latency, and note that laptop timings aren't Cloud Run timings."
- What I (Claude Code) did:
  - `src/kural/relay/embedder.py`: one RETRIEVAL_QUERY embedding call for query_original + query_en (deduped); timeout + one retry on transient errors.
  - `src/kural/relay/retriever.py`: `Retriever.search()` → `SearchOutcome(result, timings{embed_ms, knn_ms, total_ms}, ranked)`. Pipeline: parallel KNN (limit 20, COSINE) → min-score drop per list → source_types filter → tag/cabinet boost → cabinet list → RRF k=60 → diversity (cap 2/type, safety keep) → 120-word snippets.
  - `VectorStore` / `ServiceDirectory` protocols with Firestore implementations: projection without the 768-float vectors; KNN timeout + one retry; services cached.
  - Every step is a switch in `RetrieverOptions`.
  - `scripts/probe_retrieval.py` measures the steps on the acceptance queries.
  - New config `RETRIEVAL_TIMEOUT_S` (4 s).
  - Tests: 16 unit tests with a fake embedder/store, plus 4 `live` acceptance tests (`uv run pytest -m live tests/relay`).
  - The T09 httpx guard now checks import statements instead of the word "httpx".
- Key decisions + why (decision 36): the service's cabinet becomes a **third ranked list** in RRF (retrieved chunks tagged with the service's cabinet, ordered by similarity), on top of the spec's +1-rank tag/cabinet boost. The spec boost alone never moved the Tamil CAB-C14 chat above rank 16. The safety-keep rule now swaps within the safety chunk's own source type, so the 2-per-type cap holds. Step 4 (re-embedding non-English chunks with the summary first) was measured offline and **not applied**: too small an effect.
  - Two bugs found while measuring:
    - (1) Firestore drops the computed `distance` field when the query has a `select()` projection unless `distance` is listed. Every similarity silently became 0 and all results were empty. Fixed, and a missing distance now raises an error.
    - (2) From the laptop, one KNN stream hung until gRPC's deadline and an embedding call hung then failed with `ReadError`. Both calls now have a timeout and one retry, so a hung call can't stall a voice turn.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: the cross-language evidence. Real Firestore (100 chunks) + gemini-embedding-001; query_en = the Live model's T03 rewrite for S01, a hand-written stand-in for S07.
  - Table cells: **rank of the Tamil chat's best chunk in the fused list (✓ = in the returned top 5)**. The English source (SOP-FTTH-07 / MAN-MESH-01) was in the top 5 at every step (rank 1–2).

  | Step (cumulative) | S01 Tamil | S01 Tanglish | S01 English | S07 English → Tamil chat |
  |---|---|---|---|---|
  | 0 single query (query_original), plain KNN | 11 ✗ | 7 ✗ | 15 ✗ | 1 ✓ |
  | 1 + dual query (query_en) with RRF | 17 ✗ | 16 ✗ | 20 ✗ | 1 ✓ |
  | 2 + tag/cabinet boost (+1 rank per match, spec) | 17 ✗ | 16 ✗ | 20 ✗ | 1 ✓ |
  | 3 + diversity (2 per type, safety keep) | 17 ✗ | 16 ✗ | 20 ✗ | 1 ✓ |
  | 3b cabinet boost of 5 ranks instead of 1 | 16 ✗ | 16 ✗ | 19 ✗ | 1 ✓ |
  | **4 service's cabinet as a 3rd RRF list (adopted)** | **6 ✓** | **4 ✓** | **8 ✓** | **1 ✓** |

  - With the adopted setting, the S01 top 5 holds all three S01 sources: SOP-FTTH-07 (#004 corrective + #001 safety), **TKT-5521** (the August ticket, #2) and **CHAT-20261118-NOC**. Example: Tanglish top 5 = SOP-FTTH-07#004, TKT-5521#001, CHAT-20261118-NOC#001, MAN-ONT-01#003, SOP-FTTH-07#001. Fused ranks 6/8 still land in the top 5 because diversity skips the 3rd+ SOP chunks.
  - The dual query alone made S01 *worse*: the English rewrite pulls more English SOP chunks to the top and pushes the Tamil chat down. Its value for the S01 English and Tamil variants only shows once the cabinet signal is there.
  - Step 4 measured offline: the chat's cosine to each query for different embedding texts, against the 5th-best competitor:

    | Query | 5th-best | current title+text+summary | title+summary+text | title+summary | summary only |
    |---|---|---|---|---|---|
    | S01-ta | 0.731 | 0.710 | 0.714 | 0.719 | 0.754 |
    | S01-tanglish | 0.736 | 0.734 | 0.737 | 0.736 | 0.771 |
    | S01-en | 0.741 | 0.690 | 0.694 | 0.696 | 0.738 |
    | query_en | 0.754 | 0.672 | 0.674 | 0.665 | 0.684 |

    Reordering gains ~0.004 and even summary-only misses for English, so no re-ingest was needed.
  - **Latency, laptop in Chennai → us-central1 (not Cloud Run timings):** medians per search: single query ≈ 1.15 s (embed ~0.45 s + KNN ~0.7 s); dual + cabinet list ≈ 1.3–1.4 s (embed ~0.45–0.5 s, KNN ~0.8–0.9 s, the two KNN calls run in parallel); occasional 2.3 s runs when a second KNN connection opens, and one 3.0 s embed outlier. The T06 target of < 300 ms p50 must be measured in-region from Cloud Run (T13/T18). From here the round trip dominates.
  - pytest 306 passed + 4/4 live acceptance; ruff clean.
- Human review needed on: (1) the S07 `query_en` in the probe is mine, not the Live model's. T07's gold queries (`query_en_ref`) will test this more broadly. (2) The cabinet list favours documents about the engineer's own cabinet. That is intended (local incidents matter), but a general question asked with a service ID will also see that cabinet's chats and tickets near the top. T07 recall will show whether it costs anything elsewhere.

### 2026-12-02 14:55 IST · GOLD · Draft 20 gold queries for review (data/eval/gold_queries.jsonl)
- Prompt given (excerpt): "Yes, draft the 20 gold queries now, per handoff/mock-data-spec.md §7 … About half include a service ID and half don't … Don't copy the scenario sample questions word for word … Cover all 9 answerable scenarios, and include 2 queries for S10-style questions … Write query_en_ref yourself … Commit them as drafts and tell me when they're ready for my review."
- What I (Claude Code) did: 20 queries (2 per answerable scenario S01–S09, plus Q19/Q20 S10-style with `gold_chunk_ids: []`): 10 with a `service_id`, 10 without; languages ta 5, tanglish 6, en 7, mixed (Tamil script + English terms) 2; phrasing varied from the scenario sample questions; `query_en_ref` written as a natural English rewrite. Gold chunk IDs were picked from a fact→chunk map built with the T04b fact checker on the T05 chunks, and validated: all exist. Every line has `reviewed_by: ""` for the human pass.
- Key decisions + why: gold = **one chunk per required document**, the chunk that holds the fact the query is about, rather than every fact chunk. S01's facts span five chunks, three of them in one SOP, while diversity returns at most two chunks per source type, so "all fact chunks" would cap Recall@5 below 1 by construction. The format adds `service_id` (null when absent) to mock-data-spec §7, so T07 can split recall with/without the cabinet list.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: n/a (draft data; T07 measures it).
- Human review needed on: wording and naturalness of the Tamil/Tanglish/mixed queries, the gold chunk choice per query (especially Q10, Q11, Q18, which name fewer documents), and the two S10-style questions. Set `reviewed_by` on lines you've checked.

### 2026-12-02 15:01 IST · T07 · Retrieval eval (Recall@5) on the draft gold queries
- Prompt given (excerpt): "… Then start T07 straight away on the drafts; I'll correct them in parallel and we'll re-run T07 if my edits change any. T07 report: Recall@5 overall, split by (with/without service ID) and by language direction, comparing step 0 (single query) vs the adopted retriever, plus latency."
- What I (Claude Code) did: `uv run python -m kural.eval.recall --gold data/eval/gold_queries.jsonl` runs three modes and writes `docs/eval-report.md` between `<!-- recall:start -->` / `<!-- recall:end -->`:
  - `step0`: single query, plain KNN.
  - `adopted`: the T06 retriever with query_original only.
  - `adopted+en`: the T06 retriever with `query_en_ref` as query_en.

  Metrics: chunk Recall@5 (spec), doc Recall@5, cross-language gold-chunk recall (Tamil-side query → English source; English query → Tamil chat), unanswerable "no result" rate with top similarities, and latency p50/p95. Also filled the Summary row and test-set note in the report. `SearchOutcome` gains `top_similarity` (diagnostics only). 7 tests with a fake retriever, including that the gold file points at real chunk IDs.
- Key decisions + why: kept the retriever as adopted in T06. A measured tweak (only chunks about ≤ 2 cabinets enter the cabinet list, to keep the six-cabinet map WIKI-03 out) changed doc recall 0.92 → 0.94 and nothing else, so it was reverted rather than adding a setting for one query. Didn't tune anything against the gold set (spec: "do not tune the gold set to fit").
- Changed vs previous version: no runtime prompt changed.
- Measured effect (20 **draft** gold queries, 18 answerable; real Firestore; laptop → us-central1):

  | Slice | n | step0 chunk | adopted chunk | adopted+en chunk | step0 doc | adopted doc | adopted+en doc |
  |---|---|---|---|---|---|---|---|
  | All answerable | 18 | 0.82 | 0.72 | 0.79 | 0.86 | 0.84 | **0.92** |
  | With service ID | 9 | 0.81 | 0.74 | 0.81 | 0.85 | 0.85 | 0.89 |
  | Without service ID | 9 | 0.83 | 0.70 | 0.76 | 0.87 | 0.83 | 0.94 |
  | ta | 5 | 0.93 | 0.67 | 0.93 | 0.93 | 0.67 | 0.93 |
  | tanglish | 5 | 0.73 | 0.73 | 0.80 | 0.80 | 0.93 | 0.93 |
  | mixed | 2 | 0.83 | 0.58 | 0.58 | 0.83 | 0.83 | 0.83 |
  | en | 6 | 0.81 | 0.81 | 0.72 | 0.86 | 0.92 | 0.92 |

  - Cross-language gold chunks in the top 5 (step0 / adopted / adopted+en): Tamil-side → English source 0.74 / 0.58 / 0.74 (19 chunks); English → Tamil chat 1.00 / 1.00 / 1.00 (4 chunks).
  - Unanswerable (Q19, Q20): 0/2 return no result in every mode. Their top similarity is 0.66 vs a minimum top-1 of 0.72 on answerable queries: a threshold could separate them, but on 2 samples the margin is too thin to set one yet. Until then, saying "not in the documents" relies on the prompt's grounding rule.
  - Latency p50 / p95: step0 1175 / 2092 ms, adopted 968 / 2104, adopted+en 1361 / 1398 (embed ~0.4–0.47 s, KNN 0.47–0.9 s). Laptop timings, not Cloud Run.
  - Reading: the adopted retriever with the English rewrite finds more of the right **documents** (0.92 vs 0.86) but fewer of the exact gold **chunks** (0.79 vs 0.82). Without the rewrite it is worse than step 0, especially for Tamil queries (0.67), so query_en matters.
  - Most misses come from (1) the cabinet list promoting cabinet-tagged documents that aren't about the question (WIKI-03 cabinet map, the Adyar maintenance chat in Q03/Q12) and (2) the 2-per-type cap filled by the wrong SOP's chunks (Q07, Q17, Q18).
  - Chunk Recall@5 is below the 0.85 target; doc recall meets it.
  - pytest 313 passed (+4 live deselected); ruff clean.
- Human review needed on: the gold drafts (re-run T07 after your edits; several "misses" may be gold-choice questions, e.g. Q10 expects MAN-STB-01#003 and Q18 expects SOP-DTH-02#001). After that: decide whether to trade some cabinet-list strength for chunk recall (e.g. cap the cabinet list at 2 entries) or to accept doc-level recall as the headline metric.

### 2026-12-02 18:30 IST · CORPUS-FIX · CHAT-20261121-DTH no longer pre-empts S05
- Prompt given (excerpt): "Did you fix CHAT-20261121-DTH (remove SVC-88126, keep the S05 facts, re-ingest)? If not, do that first." Also: "headline = doc Recall@5 with chunk recall and n alongside; don't tune the cabinet list now."
- What I (Claude Code) did: rewrote the chat as an earlier case with a *different*, unnamed Adyar customer. SVC-88126 is removed, and the chat no longer says the team already concluded "STB fault" for the S05 service. The S05 fact line ("Recharge பண்ணதும் E-16 போகலனா resync பண்ணுங்க; resync-க்கும் போகலனா card slot fault, STB மாத்தணும்") is unchanged, van stock matches the seed (VAN-11 no HD box, VAN-15 one STB-HD), and "SR to the CPE team" was left out because that fact belongs to WIKI-04. `--check` 43/43 valid; ingest re-embedded exactly 1 chunk (99 unchanged). Recorded the human's metric decision as decision 37.
- Key decisions + why: `reviewed_by` stays empty (a human hasn't reviewed it). Regenerating the corpus without `--skip-valid` would overwrite this edit; `--skip-valid` keeps it because it passes the checks.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: corpus 43/43 valid; Firestore chunk CHAT-20261121-DTH#001 updated.
- Human review needed on: the Tamil wording of the rewritten lines; set `reviewed_by` if you approve it.

### 2026-12-02 19:11 IST · T10 · Relay WebSocket + Live session (resumption on go_away, reconnect on 1006)
- Prompt given (excerpt): "Then start T10 (relay WebSocket + Live session) with gemini-3.8-live and live_system_v3, including session resumption on go_away and reconnect on 1006."
- What I (Claude Code) did: `kural.relay.main:app` with `GET /healthz` and `WS /ws`.
  - `ws_handler.py`: origin check → `start` within 5 s (4408) → Firebase token verified *before* any Live session (4401) → `sessions` doc → Live → `ready` → reader loop (binary audio, `text`, `vad_end`/`playback_started` noted for T13, `ui_decision` → not_implemented until T12, `stop`) → watchdog cleanup; close codes 4000 / 4401 / 4408 / 4500.
  - `live_session.py`: `LiveSessionManager`, a connect → pump → reconnect loop:
    - uplink (queue, ~5 s cap, oldest dropped) and downlink (audio → binary; transcripts partial/final with `lang`; interrupted; turn_complete; tool calls in tasks, always answered with their id, namespace prefix stripped; tool_call_cancellation honoured; resumption handles → client + Firestore);
    - `go_away` → resume with the latest handle at the next turn boundary or 3 s before the deadline;
    - 1006 and other transient closes → `reconnecting`, backoff 0.5/1/2 s, resume; 3 failures → `error` + 4500;
    - turn and transcript rules per data-models §4 (typed text starts a turn and is its transcript).
  - `live_config_builder`: api.md §2 config + session resumption + sliding-window compression; prompt `live_system_v3`, model `gemini-3.8-live` from config.
  - `auth.py`: firebase-admin verification off the event loop; uid only as sha256[:12].
  - `session_store.py`: Firestore + in-memory stores.
  - `tools.py`: declarations from contracts/tools.json (+ stretch when ENABLE_FIELD_NOTES); `ToolDispatcher` interface + `StubDispatcher`.
  - `lang_tag.py`: data-models §6.
  - `Dockerfile.relay`; `scripts/ws_cli.py`.
  - New config `FIREBASE_AUTH_EMULATOR_HOST` (local only).
  - Tests: `tests/fakes/fake_live.py` (FakeLiveSession: scripted messages, `WaitFor`, injected 1006) + 39 new relay tests (`test_live_session.py` 15, `test_ws_handler.py` 11, `test_relay_parts.py` 13).
  - ruff: tests may use polling helpers (ASYNC109/110 ignored under `tests/**`).
- Key decisions + why (decision 38):
  - Resilience lives in the relay, so the browser keeps one socket. The client only sees `go_away`/`reconnecting` events.
  - A `go_away` resume waits for the turn to end so a spoken reply is never cut.
  - `ready` is sent by the manager on the first Live connect, before any pump starts. A test caught `reconnecting` overtaking `ready` when the link dropped right after connecting.
  - Audio queued during a reconnect is dropped as stale.
  - Local runs verify real firebase-admin tokens from the Auth emulator; there is no auth bypass in the relay.
  - Two test-harness bugs fixed along the way: Starlette's TestClient returns the close frame from `receive()` instead of raising (a helper looped forever), and the handler now cancels its child tasks if it is itself cancelled.
- Changed vs previous version: no runtime prompt changed (live_system_v3 as configured).
- Measured effect:
  - pytest 353 passed (+4 live deselected); the relay suite ran 15 times in a row, all green. ruff clean.
  - Manual run with the **real** `gemini-3.8-live` through the relay (Auth emulator token → `ws_cli.py` streaming `spike/audio/06_tanglish.wav`):
    - `ready` → user transcripts tagged `en` / `tanglish`;
    - the model called `search_knowledge` (stub answered `not_implemented`, as expected before T11);
    - **two `resume_update` handles received**: 3.8-live accepts the session-resumption config;
    - `interrupted` + `turn_complete` relayed; a Tamil spoken reply (2.8 s) asking for the service ID.
  - go_away and 1006 were exercised with the fakes, not against the real service (they can't be forced on demand).
- Human review needed on: Cloud Run settings for T17 (request timeout 3600 s for long WebSockets, session affinity); whether ALLOWED_ORIGINS should also require an Origin header once the web app exists (non-browser clients currently send none).

### 2026-12-02 19:40 IST · ORIGIN · WebSocket Origin rule + Cloud Run notes
- Prompt given (excerpt): "Origin decision: reject a WebSocket whose Origin header is present but not in ALLOWED_ORIGINS; allow requests with no Origin (non-browser clients) since the Firebase token is still required … Also add the Cloud Run settings (3600 s request timeout, session affinity) to the T17 notes in PLAN-4DAY.md."
- What I (Claude Code) did: the rule was already how T10's `origin_allowed` behaves (tests for a listed origin, an unlisted origin → 4401 and a missing origin). Added a test that a client with no Origin and a forged token is still closed with 4401 before any Live session. Decision 39. T17 row in PLAN-4DAY.md now lists the relay's Cloud Run settings (request timeout 3600 s, session affinity) and the ops-mock invoker role.
- Key decisions + why: decision 39 (human): browsers always send Origin, so the check stops other sites from using a signed-in user's token, while CLI clients keep working.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: relay WS tests 12 passed.
- Human review needed on: none.

### 2026-12-02 19:58 IST · T11 · Tool dispatcher: knowledge, service, diagnostics, stock, open SRs (acceptance partly met)
- Prompt given (excerpt): "Yes, start T11 … T11 acceptance: the S01 Tanglish clip through the relay gets a grounded spoken answer that uses search_knowledge (SOP + Tamil NOC chat) and get_service/run_diagnostics, and S10 gets 'not in the documents' rather than an invented value."
- What I (Claude Code) did:
  - `src/kural/relay/dispatcher.py`: `Dispatcher.handle(name, args, ctx)` validates args with the pydantic models, applies a per-tool timeout (`TOOL_TIMEOUT_S`, 3 s), and maps errors to contract shapes: invalid_arguments, unknown_tool, not_found, timeout, backend_unavailable; write tools → not_available_yet until T12. It never raises into the Live loop and records per-tool ms on the turn context.
  - `tool_handlers/`:
    - `knowledge` → T06 retriever; emits `citations` (doc_id, `kb://` uri) and records chunk IDs and retrieval timings on the turn.
    - `network`: get_service / run_diagnostics (reads only).
    - `stock`: check_van_stock, filtered by the service's type; get_open_requests.
    - `ids`: "88107" / "S V C 8 8 1 0 7" → SVC-88107 and "C-14" → CAB-C14, because the model passes IDs as heard.
  - `TurnContext` is now one object per turn, with an `emit` callback. Relay `get_deps` wires the retriever and the mock adapters from config.
  - `scripts/ws_cli.py` prints citations and supports `--followup` typed replies.
  - New config `TOOL_TIMEOUT_S`.
  - 26 tests (`tests/relay/test_dispatcher.py`), including one end to end through ops-mock on the Firestore emulator.
- Key decisions + why: compact results (nulls dropped from diagnostics, five fields per stock row) because every token adds latency; a write tool gets an explicit "not available yet" result instead of a stub error, so the model tells the engineer.
- Changed vs previous version: no runtime prompt changed.
- Measured effect: pytest 380 passed (+4 live deselected); ruff clean. Real runs through the local relay (gemini-3.8-live; ops-mock on 8081 reading the seeded real Firestore; Auth emulator; `TOOL_TIMEOUT_S=8` because laptop retrieval can take 2–5 s cold):
  - **S01 clip alone:** the recorded `06_tanglish.wav` has **no service ID**. Kural searched (SOP-FTTH-07 #001/#002, MAN-ONT-01) and answered with grounded safety + "measure power at the drop", then asked for the service ID. No cabinet list without an ID, so the Tamil NOC chat was not retrieved. After a follow-up "SVC-88107" it called get_service and asked for a power-meter reading, without a second search.
  - **Clip + "SVC-88107. Remote-a check pannunga, cabinet-la edhavadhu problem-aa?":** get_service + run_diagnostics + get_open_requests (all ok, ~2 s each). The answer (Tamil) said LOS means a fibre cut or connection problem and to check the patch cord and drop cable. **No knowledge search that turn, and the −31.2 dBm reading was not mentioned.**
  - **S01 sample question with the ID (typed):** get_service + search_knowledge with the service ID. Citations: **SOP-FTTH-07#004, TKT-5521#001, MAN-ONT-01#003, CHAT-20261118-NOC#001, SOP-FTTH-07#001**. Spoken Tanglish answer, safety first: "Fibre-la direct-a paakkadheenga, adhu kannukku aabathu. Patch cord mattum drop cable-la break irukka-nu check pannunga." **The splitter alarm on CAB-C14 (the NOC chat's fact) was retrieved but not voiced.**
  - **S10 (typed, SVC-88115):** search returned unrelated chunks; the answer was "GEM port config details are not in the documents", **no invented value** ✓ (it did not offer a NOC SR).
  - Tool latency from the laptop: 1.9–2.3 s per ops-mock call, 2.3–5.0 s per search (cold).
- Human review needed on: acceptance is partly met: the right tools run and both sources are retrieved, but the spoken reply uses only the SOP. Decide (1) whether to re-record the S01 clip with the service ID in it (as in the scenario's sample question), and (2) whether a live_system_v4 line should make Kural mention a known incident on the service's cabinet (from a retrieved chat or ticket) and search again once an ID arrives. T11 is not ticked until then.

### 2026-12-02 21:21 IST · P-2 · live_system_v3 → v4 (combine sources, re-search with the ID, say the reading, offer an SR); T11 acceptance
- Prompt given (excerpt): human chose "Write live_system_v4 (Recommended)": after the safety line, name a known incident on the service's cabinet from a retrieved chat or ticket; search again when a service ID arrives after an earlier search; offer an SR when the KB has no answer; measure on S01/S10 and the v3 replay set, then tick T11 if it passes. Also: "Use typed question for now" for the S01 acceptance (the recorded clip has no service ID).
- What I (Claude Code) did: new `prompts/live_system_v4.md` (v3 kept). Default in `.env.example` and `Settings` is now `live_system_v4`. Measured through the local relay (gemini-3.8-live, ops-mock on the seeded real Firestore) and with the T02 replay set (Kore, no tools). Also hit Windows Smart App Control blocking `uvicorn.exe` after a venv re-sync; `uv run python -m uvicorn …` works and is now noted in CLAUDE.md §5.
- Key decisions + why: decision 40, v4 adopted as the default prompt. It fixes the T11 gaps without regressing fillers, script or latency on the replay set.
- Changed vs previous version (v3 → v4 diff):
  - (1) New "Combine sources" rule: one short sentence with a local fact from a chat or ticket about the same cabinet, service or symptom, after the safety line (3 short sentences allowed then).
  - (2) "If a service ID arrives after you already searched, call search_knowledge again with that service_id."
  - (3) "After run_diagnostics, say the key reading and what it means."
  - (4) "…and **always offer to raise an SR** to the right team (the NOC for network configuration questions)" when the documents have no answer.
  - Everything else is unchanged.
- Measured effect (real model, one run each unless stated):

  | Case | v3 | v4 |
  |---|---|---|
  | S01 typed with SVC-88107 | get_service + search (SOP, TKT-5521, NOC chat retrieved); reply used the SOP only | run 1: search + get_service + run_diagnostics; **reply voices safety + "NOC chat-la CAB-C14 la splitter alarm… 9 customers LOS"** ✓. Run 2: same sources + open SRs; reply = SOP + offer of a fibre-team SR (chat not voiced). 1/2 voice the chat |
  | S01 clip, then "SVC-88107" | get_service only; asked for a power-meter reading | **get_service + run_diagnostics; "பவர் லெவல் -31.2 dBm, இது LOS. … கேபினட் ஸ்ப்ளிட்டரை செக் பண்ணிப் பாருங்க"** ✓ (reading stated, cabinet splitter named) |
  | S01 clip, then "SVC-88107. Remote-a check pannunga…" | get_service + run_diagnostics + open SRs; no reading stated | inconclusive: two searches, no spoken reply before the 200 s client timeout |
  | S10 (GEM port config) | "not in the documents", no SR offer | **"Company documents-la GEM port config details illa. NOC team-kku SR raise pannattuma?"** ✓ |

  Replay set (gemini-3.8-live, Kore, 10 clips × quiet/street, no tools; `spike/compare.py`):

  | Prompt | TTFA p50 quiet / street | Ack sentences | Repeated in turn | Script match | Errors |
  |---|---|---|---|---|---|
  | v3 | 1379 / 1759 ms | 12 | 2 | 17/19 | 1 |
  | v4 | 1126 / 1378 ms | 11 | 1 | 17/19 | 1 (10_en street: no reply in 30 s) |

  No regression on fillers, script or latency (single runs; latency differences are within run-to-run variance). pytest 380 passed; ruff clean.
- Human review needed on: (1) re-record the S01 hero clip with "SVC-88107" at the start, as in the scenario sample, then re-run `scripts/ws_cli.py`. (2) The "combine sources" behaviour is 1 of 2 on the typed S01, so voice evaluation (T22) should count how often the local incident is voiced. (3) Set `PROMPT_LIVE_SYSTEM=live_system_v4` in your local `.env` (it still says v3, and env values win over the default).

### 2026-12-03 15:05 IST · T11 follow-up · V01 late-ID scenario; get_service returns cabinet incidents (decision 41)
- Prompt given (excerpt): "Use the typed S01 question for T11 acceptance now. Also keep 06_tanglish.wav (no ID) as a two-turn test: clip, then the typed follow-up "SVC-88107", and check that v4 searches again and surfaces the CAB-C14 incident on the second turn. Add it to the T22 voice scenarios." Then, after the baseline failed, the human chose "get_service adds incidents (Recommended)".
- What I (Claude Code) did:
  - `data/eval/voice_scenarios.yaml` (new, T22 input) with **V01**: the no-ID clip (copied to `data/eval/audio/V01.wav`, gitignored), then a typed turn `SVC-88107`. Schema extension: a turn has `say` (spoken) or `text` (typed); `expect.tools` is a list; `expect.tool_args` / `expect.citations` added. `tests/eval/test_voice_scenarios.py` checks the file.
  - Baseline on v4, 6 runs: re-search with the ID in **1/6**, and that search did not cite the NOC chat; the CAB-C14 incident voiced in **0/6**; run_diagnostics 4/6 (2 said "-31.2 dBm, LOS"); 1 run stalled after a Live link reconnect (no reply).
  - Fix (decision 41): `src/kural/relay/incidents.py` loads chat/ticket chunks once into a cabinet → chunks map (one Firestore query; a shared load task, so a timeout only stops waiting; warmed when the relay builds its deps on the first WebSocket; refreshed every 10 min). `pick_incidents` picks chats, then tickets; within a type, docs naming the service first, then the newest; one chunk per doc. `get_service` adds `related_incidents` (≤ `RELATED_INCIDENTS_MAX`, default 2) and emits them as `citations`; a lookup failure only drops the extra. Contract: `tools.json` v2.1 (get_service description), `data-models.md §2`, `GetServiceResult.related_incidents`, `docs/api.md`, `.env.example`, CLAUDE.md env list.
  - Found on the way: the relay and ops-mock never called `configure_logging()`, so no structured logs were emitted at all; both now do. The dispatcher logs each tool call (tool, turn, normalised service/cabinet ID, arg names; never the query text, which echoes speech). Smart App Control now also blocks `pytest.exe`; `uv run python -m pytest` works.
- Key decisions + why: decision 41. A deterministic tag lookup in the relay instead of a prompt rule, because the prompt rule worked 1 in 6. No embedding, no LLM: it doesn't add a runtime LLM call or a second decision-maker; the model still decides what to say.
- Changed vs previous version: `contracts/tools.json` 2.0.0 → 2.1.0, get_service description now mentions related_incidents and says to mention a fitting one in one short sentence after the safety line. No `/prompts` file changed (still live_system_v4).
- Measured effect (gemini-3.8-live, live_system_v4, local relay, real Firestore, 6 runs each):

  | V01 turn 2 (after "SVC-88107") | v4 baseline | + decision 41 |
  |---|---|---|
  | CAB-C14 NOC chat cited | 0/6 | **6/6** (via get_service) |
  | CAB-C14 incident voiced ("NOC chat-la CAB-C14 splitter alarm, 9 customers LOS") | 0/6 | **6/6** |
  | search_knowledge again with the service ID | 1/6 | 4/6 |
  | run_diagnostics called | 4/6 | **0/6** ✗ |
  | Stalled (no reply) | 1/6 | 0/6 |

  Incident lookup from the laptop: cold load > 1.5 s (first call times out, the load finishes in the background), then 0 ms. get_service 0.9–2.8 s from the laptop. pytest 393 passed; ruff clean.
- Human review needed on: (1) **run_diagnostics dropped to 0/6** on V01: the model now answers from the incident and skips the reading. Options: a get_service description line "then run_diagnostics", or accept it (the incident is the root cause). (2) In 3 runs the CLI sent "SVC-88107" after Kural's short acknowledgement, before its turn-1 answer; the T22 harness must wait for the answer after tools, not the first turn_complete. (3) TKT-5533's front matter has `cabinet_ids: []` but its text and chunk tags say CAB-C14 (corpus review).

### 2026-12-03 19:25 IST · T11 follow-up · related_incidents guardrails (decision 42); Live reconnect replays the open turn (decision 43)
- Prompt given (excerpt): "Guardrails for related_incidents: only chat/ticket chunks whose cabinet tag exactly matches the service's cabinet; none for DTH … Return them as 'related incidents on this cabinet' with date and citation, not as the cause. The model decides relevance. Prefer the most recent; drop ones older than about 90 days relative to the newest corpus date … Contract change is additive … Re-run V01 six times and report: how often turn 2 now voices the CAB-C14 incident, TTFA, and any stall. Also look into the run that stalled after the Live reconnect."
- What I (Claude Code) did:
  - **Dates:** `src/kural/ingest/dates.py` takes the date from the chat ID or the ticket's `Date:` line (three formats in the corpus). Ingest stores `doc_date` on `kb_docs`/`kb_chunks`. `scripts/backfill_doc_dates.py` set it on the 22 live chat/ticket chunks without re-embedding. Test: every chat and ticket in the corpus gets a date.
  - **Guardrails** (`src/kural/relay/incidents.py`, `get_service` handler):
    - exact cabinet tag; never for DTH;
    - dated chats/tickets only, newest first (same date: chat first);
    - none older than `RELATED_INCIDENTS_MAX_AGE_DAYS` (90) before the newest chat/ticket in the corpus;
    - each item has `date` and is cited;
    - `related_incidents_note` says "Context only, not a confirmed cause: mention one only if it fits the symptom, with its date."
    - Dropped my earlier "tickets naming the service first" ranking in favour of plain recency.
    - Real DB: CAB-C14 → CHAT-20261118-NOC (18 Nov) + TKT-5533 (27 Oct); TKT-5521 (12 Aug) is now outside the window. CAB-C16's March ticket is dropped too.
  - **Contract (additive):** `RelatedIncident` model; `GetServiceResult.related_incidents` and `related_incidents_note` optional; `tools.json` 2.2.0; `data-models.md` §1 (`doc_date`) and §2; `docs/api.md`; parity test in `tests/shared/test_models.py`; `.env.example` and the CLAUDE.md env list.
  - **Reconnect stall** (decision 43): a link that dies mid-turn loses that turn: frames sent to the dead link, cancelled tool calls, and a resume handle from before the turn. The resumed session then waits for input already given. On reconnect, the relay now replays the open turn's transcript as text: same client turn, no new transcript event, the cut reply's text reset, queued typed text not doubled, a completed turn never replayed. 4 new FakeLiveSession tests.
  - **The 101 s silence in the first re-run** (relay log: clip ended ~13:45:25, first tool call 13:47:17, no error or reconnect) was the test client. `ws_cli` stopped sending audio 1.5 s after the clip, so the Live API's activity detection never closed the turn. `ws_cli` now keeps the mic open with silence until reply audio arrives (1.5–20 s), as a real mic does. It also prints TTFA per turn, follows up only after the clip's speech has ended, and reports a stall after `--timeout` instead of hanging.
- Key decisions + why: decision 42 (the human's guardrails; corpus-relative age because the demo corpus is fixed in Nov 2026); decision 43 (replaying user input is neither an LLM call nor a decision; the guard must keep confirmations single-use in T12 so a replayed "yes" can't double a write).
- Changed vs previous version: `contracts/tools.json` 2.1.0 → 2.2.0, get_service description: incidents are "context, not a confirmed cause … mention one only if it fits the symptom, with its date … otherwise ignore it". No `/prompts` change (live_system_v4).
- Measured effect (gemini-3.8-live, live_system_v4, local relay, real Firestore; V01 = no-ID clip, then typed "SVC-88107"):

  | V01 turn 2 | v4 only (6) | + decision 41 (6) | + 42/43, old CLI (6) | + 42/43, open-mic CLI (6) |
  |---|---|---|---|---|
  | CAB-C14 NOC chat voiced | 0 | 6 | 4 (3 dated "Nov 18") | **4, all dated "November 18"** |
  | Other | — | — | 1 voiced the Aug ticket (from its own search_knowledge, not related_incidents); 1 no output transcript | 1 said only "-31.2 dBm, adhu LOS" (chose not to mention it); 1 CLI stopped after a "பார்க்கிறேன்" ack turn |
  | run_diagnostics | 4 | 0 | 4 | **5** |
  | Turn 2 TTFA (from sending the ID) | — | — | 3.5 / 4.4 / 5.6 / 6.1 / 6.1 / 6.2 s | 2.7 / 3.0 / 4.0 / 4.1 / 4.1 / 4.5 s (median 4.0 s) |
  | Stall / reconnect | 1 stall after a reconnect | 0 | 1 × 101 s silence (client), 0 reconnects | **0 / 0** |

  Turn 2 TTFA includes get_service + run_diagnostics from the laptop (0.9–1.5 s + 0.6–1.1 s) before the model speaks; Cloud Run will be lower. Turn 1 TTFA (0.0–0.2 s from the end of the clip) isn't meaningful for this clip: the model starts answering at the pause inside the question. The replay path did not trigger live (no link drops in 12 runs) and is covered by unit tests only. pytest 409 passed; ruff clean.
- Human review needed on: (1) whether "mention it only if it fits" is the right bar: 1 of 6 answers stated the reading but not the incident. (2) The T22 harness must treat a short acknowledgement turn as not yet answered (run 4). (3) T14 web client: keep streaming mic frames (silence included) until the reply starts; never stop sending at the end of speech. (4) T12: confirmation IDs single-use, so a replayed turn can't double a write.

### 2026-12-03 21:24 IST · T07 re-run · Recall@5 on the reviewed gold queries (draft vs reviewed)
- Prompt given (excerpt): "Gold queries are reviewed (data/eval/gold_queries.jsonl; review assisted by ChatGPT, applied and adjusted by Claude: neutral Q18 wording, Q03 kept English, Q07 kept Tamil). Re-run T07 and report draft vs reviewed numbers side by side, and log the review provenance in prompt-log." Human chose to record provenance in `reviewed_by`.
- **Review provenance:**
  - Drafts: Claude Code, 2 Dec (commit c258bab).
  - Review: suggestions from ChatGPT; applied and adjusted by Claude, with three adjustments the human named: neutral wording for Q18, Q03 kept in English, Q07 kept in Tamil. Approved by the human.
  - `reviewed_by` on all 20 rows = "human (ChatGPT-assisted review, applied by Claude Code) 2026-12-03".
  - The review sheet `data/eval/gold_review.md` was the working aid; it is not committed and not for submission.
  - Tool note: ChatGPT was used only offline on eval data, not in the product.
- **What the review changed (vs c258bab):**
  - 7 gold chunks removed as not answering the query: Q02 SOP-FTTH-07#003, Q03 SOP-WIFI-03#003, Q09 WIKI-04#001, Q10 MAN-STB-01#003, Q12 WIKI-02#002, Q17 WIKI-05#001, Q18 SOP-DTH-02#001.
  - 6 queries reworded to sound like an engineer or to be neutral: Q01, Q03 ("SVC-88112", "channel"), Q10, Q13, Q17, Q18 (adds partial viewing; "how should I escalate").
  - No query added or removed; languages and service IDs unchanged.
- What I (Claude Code) did: ran `kural.eval.recall` on the reviewed gold (report block regenerated: "20 human-reviewed"). Also re-ran the draft gold on today's corpus, to separate the review's effect from the CHAT-20261121-DTH rewrite made after the draft run. Added a hand-written comparison under the generated block in `docs/eval-report.md`. Ticked the gold row in PLAN-4DAY.md.
- Key decisions + why: per decision 37, headline = doc Recall@5 with chunk recall and n. Chunk recall is 0.86 ≥ 0.80, so the "top-2 cabinet entries" experiment is **not** triggered.
- Changed vs previous version: no prompt changed.
- Measured effect:

| adopted+en (headline mode) | Draft gold, 2 Dec corpus | Draft gold, today's corpus | **Reviewed gold, today's corpus** |
|---|---|---|---|
| Doc Recall@5 (n = 18 answerable) | 0.92 | 0.92 | **0.98** |
| Chunk Recall@5 | 0.79 | 0.77 | **0.86** |
| With / without service ID (chunk) | 0.81 / 0.76 | 0.78 / 0.76 | 0.81 / 0.91 |
| ta / tanglish / mixed → en (chunk) | 0.74 (19) | 0.68 (19) | 0.72 (18) |
| en → ta (chunk) | 1.00 (4) | 1.00 (4) | 1.00 (4) |
| step 0 chunk / doc | 0.82 / 0.86 | 0.82 / 0.86 | 0.90 / 0.93 |
| Unanswerable with no result | 0/2 | 0/2 | 0/2 |
| Misses (gold chunks not in top 5) | 10 queries | 11 queries | 6 queries |

  - Reading the table: the corpus edit alone cost 0.02 chunk recall (Q05 now misses SOP-DTH-02#004). The review's +0.09 chunk / +0.06 doc comes mostly from removing gold chunks that were misses, so it measures cleaner gold, not a better retriever.
  - Q03's neutral rewording ("channel", no "Wi-Fi") costs one chunk: SOP-WIFI-03#004 is now missed.
  - Remaining misses (adopted+en): Q03, Q04 (SOP-WIFI-03#003), Q05 and Q06 (SOP-DTH-02#004), Q07 (SOP-FTTH-03#003), Q17 (SOP-DTH-02#001). All are second SOP chunks behind a chat/ticket/manual of the same topic; the per-type cap (2) and RRF push them to rank 6+.
  - Latency p50 1.36 s (adopted+en, laptop).
  - Unanswerable queries still return results (top similarity 0.66 vs 0.73 minimum for answerable). The model, not the retriever, has to say "not in the documents" (as on S10 in T11).
- Human review needed on: whether the 6 remaining misses justify a retriever change (for example raising the per-type cap for `sop` when the query has no service ID). Not needed under decision 37.

### 2026-12-03 21:45 IST · Corpus · Chat speaker roster (one name = one team); 8 scenario chats reviewed by Indu
- Prompt given (excerpt): "Normalise chat speaker labels in data/corpus/chat/*.md with a fixed roster (one name = one team): Karthik (NOC · night), Siva (NOC · day), Ramesh (Field · Velachery), Suresh (Fibre team), Murugan (DTH lead), Bala (DTH field), Prakash (Field · Guindy), Dinesh (Field · Adyar). Map each existing speaker by their role in that chat. Edit labels only; don't change message text or facts. Run generate --check, set reviewed_by: "Indu" on the 8 scenario chats (I've reviewed them), re-ingest changed chunks, commit." Human answered one question: change the single in-text vocative in CHAT-20261124-FLD.
- What I (Claude Code) did: relabelled all 12 chats with an explicit per-chat old → new map. A scripted check confirmed the message text after every label is unchanged, apart from the one approved vocative.
  - **Constraints honoured:** each speaker mapped by role and area (WIKI-03 cabinet → area: Adyar C11/C12, Velachery C13/C14, Guindy C15/C16). Vans stay with one owner each: VAN-07 (FTTH) = Ramesh, VAN-11 (DTH) = the DTH team (Bala takes from it; Murugan reports its stock), VAN-15 (mixed) = Dinesh. Names spoken inside messages still match their speaker: "Karthik," / "ஆமா Suresh" (14 Nov), "Noted Karthik" (22 Nov), "Super Ramesh" (24 Nov).
  - **Per-chat map:**
    - 10 Nov: Karthik → Dinesh, Ramesh → Ramesh.
    - 12 Nov (S02, Adyar Wi-Fi): Karthik → Dinesh, Siva → Siva.
    - 14 Nov (Adyar maintenance): Karthik → Karthik, Ramesh → Dinesh (works near CAB-C11), Suresh → Suresh.
    - 15 Nov (S04): Ramesh (senior, tip) → Ramesh, Karthik → Prakash, Siva → Dinesh.
    - 16 Nov (S07, Adyar mesh): Karthik → Dinesh, Ramesh (NOC) → Siva.
    - 18 Nov (S01): the morning asker → Siva (NOC · day), the one reporting the night alarm → Karthik (NOC · night), Suresh → Suresh.
    - 19 Nov (STB update): Karthik → Bala, Ramesh → Murugan, Suresh (NOC) → Siva.
    - 20 Nov (S03): pattern-sharer → Murugan, Guindy-bound engineer with VAN-11 → Bala.
    - 21 Nov (S05): engineer at the customer → Bala, advisor "அண்ணா" → Murugan, VAN-15 owner → Dinesh.
    - 22 Nov (S06): Karthik → Karthik, Ramesh → Prakash (in Guindy), Suresh → Suresh.
    - 23 Nov (S09): Karthik → Bala, Murugan → Murugan, second DTH speaker → Ramesh (Velachery local).
    - 24 Nov (Guindy van breakdown): Karthik → Prakash, Ramesh → Ramesh, Suresh → Suresh.
  - **One text change** (human-approved): in CHAT-20261124-FLD, "கார்த்திக், mechanic…" → "பிரகாஷ், mechanic…", because the addressed engineer is now Prakash.
  - `reviewed_by: "Indu"` on the 8 scenario chats (S01–S07, S09).
  - `generate --check`: 43 ok (10 reviewed).
  - Re-ingest: 14 chunks enriched + embedded (12 chats + WIKI-04 #001/#003, the human's uncommitted WIKI-04 edit, committed separately), 86 unchanged, 0 failed, 58 s. `doc_date` is written by ingest now.
- Key decisions + why: map by role in that chat, not by the old name, as asked. Where the roster has one person per area/team, other teams' people stand in. 15 Nov has two non-Velachery field engineers discussing Velachery complaints; 23 Nov has Ramesh as the second DTH-side speaker.
- Changed vs previous version: no prompt changed. Chat chunk text changed (labels), so the embeddings changed slightly.
- Measured effect: pytest 409 passed; ruff clean. Retrieval not re-measured (labels only); T07/T11 can be re-run if needed.
- Human review needed on:
  - (1) Two role compromises: 15 Nov (Prakash/Dinesh on Velachery tickets) and 22 Nov (Karthik, NOC · night, posting at 09:15; kept because "Noted Karthik" names him).
  - (2) Tickets still name engineers ("Engineer: Karthik (Fibre team)" etc. in 10 tickets); out of scope here.
  - (3) `data/eval/gold_review.md` quotes the old labels (not committed).

### 2026-12-03 23:55 IST · T12 · ConfirmationGuard + propose/confirm tools + post-check
- Prompt given (excerpt): "Leave the retriever. Before the final eval report, re-run T07 once on the relabelled corpus (85 s) so the published numbers match the final data. Now start T12." Spec: handoff/tasks/03-relay-client.md T12, contracts/data-models.md §4. Human decisions during the task: write timeout = outcome unknown, stay pending (decision 45).
- What I (Claude Code) did (tests first):
  - `guard_tokens.py`: NFC + casefold, split on whitespace/punctuation (no `\b`), neutral phrases removed, yes = an affirmation and no negation. 27 tests, including `சரி` intact, "book" ≠ ok, and NFD-decomposed `போடுங்க`.
  - `pending_store.py`: Memory and Firestore stores. `transition(expected → new)` is atomic (Firestore transaction; on contention it re-reads and retries 3 rounds, returning False when another writer won). Emulator tests include a 5-way race with exactly one winner (6/6 runs).
  - `guard.py` `ConfirmationGuard.propose / confirm / expire_stale`:
    - **propose:** pydantic plus domain rules (service exists; cabinet known; parts in the catalogue; action fits ftth/dth; channel allowed for the band; band required); rate limit on committed writes per session; template read-backs (`reprovision_ont` always says ~2 minutes offline); IDs normalised.
    - **confirm**, every §4 check in order: session, expiry, already decided, later turn for voice, explicit yes (UI taps skip both). Then one adapter call with key = confirmation_id; after a remote fix, diagnostics again as `post_check`.
    - A per-ID lock and the atomic transition mean concurrent voice + UI confirms write once. `action_update` goes out on every change; failed writes are logged with their cause.
    - 40 tests.
  - `tool_handlers/actions.py`: `propose_service_request`, `propose_remote_fix`, `confirm_action`; the confirm runs shielded, so a tool timeout never leaves the store and the screen out of step.
  - **Wiring:** dispatcher (write tools only when a guard is wired; `WRITE_TOOL_TIMEOUT_S`); `ws_handler`: `ui_decision` → the same `guard.confirm(via="ui")`, then a model note from `prompts/ui_decision_note_v1.md` via `LiveSessionManager.push_context` (a turn with no user transcript, so it can never pass as a spoken yes); 30 s expiry timer per session. `main.py` shares the adapters and the cached service directory (`known_cabinet`).
  - **Acceptance test:** no `.create(` / `.execute(` outside `guard.py` and the adapters; two reviewed store calls are allow-listed by exact line.
  - End-to-end WS test: model proposes → card → `ui_decision` → committed → the model hears the outcome; one write.
  - `scripts/ws_cli.py` prints `action_update`.
- Found in the live runs (gemini-3.8-live, local relay, ops-mock on the real Firestore, demo data reset afterwards with `scripts/seed.py --reset --yes`):
  1. **A write timeout was stored as `failed` although the backend had made the SR** (POST > 3 s × 2 from the laptop; SR-20001 existed). Human chose decision 45: `AdapterError.uncertain` (timeouts, dropped connections, 5xx) → outcome `unknown`, still `pending`, retry window restarts; the next yes retries with the same key, so no duplicate. Writes get `ADAPTER_WRITE_TIMEOUT_S` 5 s, write tools 15 s.
  2. **The model proposed the same fix 3x in one turn → 3 cards.** Decision 46: an identical pending proposal returns the same confirmation_id.
  3. **Spoken read-back ≠ proposal** (B3): the guard's read-back was "Move the Wi-Fi of SVC-88112 to 2.4 GHz channel 1", but the model said "…5 GHz band-க்கு மாத்தலாம்". The engineer's "ok" committed 2.4 GHz ch 1 (RA-0002, post_check ok). The guard cannot check speech; flagged for a prompt decision (see below).
  4. "hmm, wait" after a proposal → no confirm_action, no write ✓.
- Key decisions + why: decisions 45 and 46. Read-back templates are deterministic data in `guard.py` (not LLM prompts); the UI note is a prompt file (CLAUDE.md §7).
- Changed vs previous version: new runtime prompt file `prompts/ui_decision_note_v1.md` (relay → model after a tap). `live_system_v4` unchanged. Contracts: data-models §2 (cancelled, expired, unknown, not_found and failed confirm outcomes), §3 (`AdapterError.uncertain`, write timeout), §4 step 6 (unknown outcome); api.md (`ui_decision`, `action_update`, write timeouts); new config `WRITE_TOOL_TIMEOUT_S`, `ADAPTER_WRITE_TIMEOUT_S` in Settings, `.env.example` and CLAUDE.md.
- Measured effect:
  - pytest 479 passed (+70 since T11 follow-up); ruff clean.
  - Live: SR committed after "sari, podunga" (SR-20001; confirm 8.7 s from the laptop). Fix committed after "ok, pannunga" (RA-0002, post_check ok; confirm 6.3–10.7 s from the laptop, incl. the re-diagnose).
  - Cloud Run in us-central1 should cut these sharply (T17 to measure).
- Human review needed on:
  - (1) **Read-back fidelity:** the model paraphrased the proposal's parameters wrongly. Options: a live_system_v5 line "say the read-back's action and values exactly; never change band/channel/priority/team", and/or make the T14 action card the primary confirmation surface.
  - (2) `ws_cli` voice/typed confirmations only; a spoken "sari" via the mic path is untested live (input transcription timing vs the confirm call).
  - (3) Unknown-outcome retry needs the engineer to say yes again; if the action expires first, nothing is retried (the backend may hold the record).

### 2026-12-04 09:08 IST · T12 follow-up · Automatic write retry + background re-check (decision 47); ops-mock idempotency race; write latency from the laptop
- Prompt given (excerpt): "on a write timeout, let the relay retry once automatically with the same confirmation_id/idempotency key … before involving the engineer. Only if that also times out, keep it pending and have Kural say it's checking, not ask for a fresh yes straight away. Never report success until the backend confirms. And find out why the POST took >6 s from the laptop (Firestore round trips?): note the timing and re-check it on Cloud Run in T18."
- **Why the POST is slow (measured from the laptop, warm unless noted):**
  - One Firestore call is ~770 ms (doc get 770, query 802, set 774); a counter transaction ~1.1 s (2.2 s cold).
  - ops-mock's SR create makes ~8 sequential round trips: replay check, service read (+ cabinet query), counter transaction, SR write, replay write. That is ≈ 4.2–5 s warm.
  - Measured POSTs: 8.4 s (cold), 6.0 s, 4.6 s. A same-key replay takes 0.3 s.
  - So the time is distance to us-central1, not the code. T18 re-measures on Cloud Run (note added to the plan).
- **Bug found by the measurement:** with a 5 s write timeout and 6–8 s POSTs, the HTTP client's retry (same key) arrived while the first request was still running. ops-mock's check-then-act idempotency let both create an SR; a test reproduced it.
  - Fix: `claim_replay` reserves the key atomically (Firestore `create()`). A concurrent same-key request waits (`IDEMPOTENCY_WAIT_S`) for the first response and returns it with 200, or gets 503 + Retry-After while it is still running. A failed request releases its claim.
  - Tests: 3 concurrent same-key POSTs → one SR (3/3 runs); release after a 422; 503 when in flight.
- **Guard (decision 47):**
  - An uncertain write (timeout/5xx) is retried at once with the same key.
  - If still uncertain: stays `pending`, the retry window restarts, the model hears `checking` ("don't ask for a new yes, don't say it is done"), and `action_update(pending, reason=checking)` goes out.
  - A background re-check (same key, `WRITE_RECHECK_S` × `WRITE_RECHECKS`) delivers the result to the screen and, as a note (`prompts/action_result_note_v1.md`), to the model.
  - After all re-checks are uncertain, Kural asks whether to try again.
  - If the backend is slower than `WRITE_TOOL_TIMEOUT_S - 2`, the model gets `checking` and the result follows as a note.
  - While a write or re-check runs, confirms and taps return `checking` and start nothing, and expiry skips it. Success only on a backend-confirmed write.
  - UI taps now run without blocking the audio reader.
  - 5 new guard tests.
- Key decisions + why: decision 47 (the human's rule; the ops-mock race fix makes the same-key retry truly safe).
- Changed vs previous version: new prompt file `prompts/action_result_note_v1.md` (relay → model). Contracts: data-models §2 (`checking`) and §4 step 6; OpenAPI 503 on both POSTs; api.md; config `WRITE_RECHECK_S`, `WRITE_RECHECKS`, `IDEMPOTENCY_WAIT_S`.
- Measured effect:
  - pytest 484 passed; ruff clean.
  - Live, S01 SR from the laptop: the first POST ran past 5 s, the client's same-key retry got the replay (ops-mock log: 200), and the guard committed SR-20004 after 10.7 s. Kural said the ID only then. The `checking` path did not trigger live (the client-level retry absorbed it); unit tests cover it.
  - Demo data reset afterwards.
- Human review needed on: run A2 repeated the read-back problem in a new form. Kural asked "already SR-20004 open… update the same SR?", but the pending action was a new SR, so "sari, podunga" created SR-20005. Writes are now exactly-once per confirmation, but the spoken question can still differ from the pending action. Options:
  - (a) live_system_v5: read the read-back's action and values exactly;
  - (b) a guard rule: refuse a new SR when an open SR exists for the same cabinet/service and team (`duplicate_open_sr`), so the model must say so;
  - (c) the T14 card as the main confirmation surface.

### 2026-12-04 10:14 IST · P-3 · live_system_v4 → v5 (say the read-back word for word); deterministic read-back, one card, duplicate-SR rule (decisions 48, 49)
- Prompt given (excerpt): human chose "live_system_v5 rule" and "Guard: refuse duplicate SR", and: "Also make the read-back deterministic: the guard builds readback_text in code from the pending action (action, band, channel, team, priority, target), returns it from propose_*, and the model must speak that text, not its own paraphrase. The web action card shows the same text, and 'confirm' only ever applies to the action on that card. Add a test that the spoken read-back (output transcript) matches readback_text on the S01 and S02 runs, and log any mismatch as a metric in T13."
- What I (Claude Code) did:
  - **Guard:** the read-back was already built in code; now a new proposal supersedes every other pending action of the session (`cancelled`, reason `superseded`), so exactly one action is pending (the card's) and a confirmation can only reach it.
  - **Duplicate rule** (decision 49): an SR is refused as `duplicate_open_sr`, naming the open SR, when an open SR with the same team exists for the same service, or a cabinet-wide open SR covers the cabinet. `ServiceRequestSummary.service_id` added (null = cabinet-wide).
  - **`src/kural/relay/readback.py`:** a deterministic matcher. Target IDs, priority, team ("<team> team"), band and channel from `readback_text` must be heard. Strict conflicts: priority, team, any SR/RA ID. Band/channel conflicts only when the proposed value is missing, because Kural may describe the current state.
    - Unit tests use the real T12 transcripts (5 GHz vs 2.4/ch 1; "update SR-20004?"; a Tamil paraphrase without the team).
  - **Relay:** judges once per user turn (speech across model turns; latest read-back only) and logs `readback check`. `LiveSessionManager.readback_checks` is kept for the T13 metric (plan row updated).
  - **`src/kural/eval/ws_client.py`** (the T22 headless client, started now): typed turns; a turn ends at `turn_complete` with no open tools plus a 4 s grace in which only speech, tools, actions or audio count.
  - **Live test** `tests/relay/test_readback_live.py` (`-m live`, `--relay-url`, `--relay-token`), runnable against Cloud Run in T18.
  - **`prompts/live_system_v5.md`:** say `readback_text` word for word, then a short yes question in the user's language; never describe another action (propose again; the new card replaces the old); `checking` and `duplicate_open_sr` handling. Default prompt is now v5.
- Changed vs previous version (v4 → v5):
  - "read back the returned readback_text in the user's language" → "say readback_text word for word … keep every ID, team, priority, band and channel as written".
  - New: never describe a different action, propose again instead.
  - New: `checking` → say you are checking, no new yes.
  - New: `duplicate_open_sr` → say the open SR's ID.
  - Rest unchanged.
- Measured effect (gemini-3.8-live, local relay, S01 SR + S02 fix proposals, nothing confirmed):

  | Prompt | Exact read-back heard (client-side matcher) | Notes |
  |---|---|---|
  | v4 | 3/4 proposals (+1 run that asked before proposing) | earlier v4 sessions: "5 GHz" vs 2.4/ch 1; "update SR-20004?" vs a new SR |
  | v5 | **6/6** A/B runs; live pytest 13/15 (S01 and S02, 1 fail each in the first batches) → **19/21** | v5 often says a short paraphrase first, then the exact read-back |

  - Relay-side verdicts after the per-turn fix: 4/4 judged sessions matched.
  - First relay version: a check at every model `turn_complete` gave false mismatches (partial speech; superseded proposals). Fixed and covered by a test.
  - pytest 498 passed (incl. emulator); ruff clean.
  - The T02 replay set was not re-run (v5 changes only the action rules; no tools in the replay set).
- Human review needed on:
  - (1) v5 is 19/21, not 21/21: the card (T14) stays the authoritative surface.
  - (2) The paraphrase-then-verbatim habit adds speech time on each proposal; T22 can measure it.
  - (3) Live tests leave unconfirmed `pending_actions` documents in Firestore (they never commit). A cleanup script, or a TTL policy on `expires_at`, can be added with T17.

### 2026-12-04 13:20 IST · T13 · Metrics and latency tracker (one latency event + one turns doc per user turn)
- Prompt given (excerpt): "Start task T13 (R-4, metrics and latency tracker) … TurnMetrics … server timestamps … retrieval and adapter times … client vad_end and playback_started … usage_metadata tokens → cost_est_usd … At turn end, emit exactly one latency WS event and write exactly one turns doc … grounded … Store transcripts only if STORE_TRANSCRIPTS=true … Read-back fidelity (decision 48) … readback_mismatch count and rate per session … first-time-fix proxy: resolved vs escalated … Contracts first … Do not commit my modified .docx/.pptx files or data/eval/gold_review.md."
- What I (Claude Code) did:
  - **Probe first** (real Live model, scratch script): one `usage_metadata` block per model response, not cumulative. Its prompt count includes the conversation so far (turn 2's prompt held turn 1's audio reply as input audio), and `total` includes thinking tokens.
  - **`src/kural/relay/metrics.py`:**
    - `TurnRecorder`: per user turn, holding relay_first_audio_ms, client TTFA, tools, embed/knn/retrieval, adapter ms, usage, grounded, SR/fix flags.
    - `SessionStats`: read-back checks/mismatches/rate, resolved, escalated, outcome.
    - `usage_from`, `cost_usd`, `peak`.
    - `build_turn`: the latency event + turns doc; transcripts only with STORE_TRANSCRIPTS.
    - `TurnStore` (Firestore/Memory, id `{session}_{turn:04d}`).
    - `TimedAdapter` + `current_turn` ContextVar, so adapter time lands on the turn without the adapters knowing.
    - `TurnTracker`: the turn lifecycle (decision 50).
  - **Wiring:**
    - `live_session.py`: speech frames, text, usage, model audio, activity, `turn_complete`, tool results, committed `action_update`s, snapshot at close, flush at session end.
    - `dispatcher.py`: sets `current_turn` around each tool.
    - `knowledge.py`: adds retrieval timings.
    - `ws_handler.py`: `vad_end` / `playback_started` merge; UI taps emit through the manager so committed SRs/fixes count; session stats written at close.
    - `main.py`: `TimedAdapter` around the three adapters; `FirestoreTurnStore`.
  - **Contracts:** `LatencyMsg` + `hops.knn_ms`, `cost_est_usd`, `readback_matched`, session `readback_checks/mismatches/mismatch_rate` (ws-protocol schema too); `TurnMetrics` + session_id, ended_at, readback, readback totals, outcome; `TurnUsage.thinking_tokens`; `SessionDoc` + readback totals, resolved, escalated, outcome; data-models §1 table; api.md §1. New config `METRICS_FINALIZE_GRACE_S`, `METRICS_SPEECH_PEAK`. `ws_cli` prints latency.
  - **Tests** (`tests/relay/test_metrics.py`, 15):
    - one event + one doc per user turn even when the model answers in parts;
    - grounded and retrieval sums;
    - usage → tokens → cost, summed across blocks;
    - client TTFA from vad_end/playback_started and the relay hop;
    - adapter time through the dispatcher;
    - read-back count/rate per session;
    - resolved vs escalated (4 cases);
    - transcripts stored only when allowed, and never in logs (caplog at DEBUG);
    - FirestoreTurnStore on the emulator.
- Key decisions + why: decision 50 (turn boundary, relay hop definition, cost summation, resolved/escalated definitions).
- Changed vs previous version: no prompt changed.
- Measured effect:
  - pytest 513 passed in 5 of 7 full runs (19–27 s); ruff clean. **2 runs hung on Firestore-emulator tests** (at `test_pending_store` and around `test_dispatcher`'s emulator test). It was seen once in T12 too, before any T13 code; it did not recur with `-o faulthandler_timeout=60`, so there is no stack yet. It looks like the local emulator fixture on Windows, not the metrics code.
  - **Live** (gemini-3.8-live, local relay, `STORE_TRANSCRIPTS=false`), 3 user turns → 3 latency events and 3 `turns` docs; transcripts null; session doc `readback_checks 1, mismatches 0, outcome open` (the SR was cancelled).
    - Turn 2 (SR proposal): relay_first_audio 6.5 s, tools 10.7 s of which adapters 7.6 s (laptop → us-central1, see the T18 note), read-back matched.
    - **Cost:** input text tokens 3,052 → 7,048 → 10,308 across turns (system prompt + tools + history billed again each turn); 0.2 → 1.1 US cents per turn at the configured prices.
- Human review needed on:
  - (1) Per-turn cost grows with the conversation. Context-window compression is already on; T22 can report cost per resolved session.
  - (2) Client TTFA needs the web client (T14) to send `vad_end` / `playback_started`; the CLI doesn't, so `ttfa_ms` is null in CLI runs.
  - (3) `METRICS_SPEECH_PEAK` (1000) should be checked against a real noisy mic in T14/T22.
  - (4) The CLI still sends its follow-up after a short acknowledgement in typed mode (turn 1 above); `src/kural/eval/ws_client.py` handles this for T22.
  - (5) The intermittent emulator-test hang: run with `-o faulthandler_timeout=60` to capture a stack when it recurs; CI (Cloud Build) should give each emulator test a timeout.

### 2026-12-04 18:49 IST · T14 · Web client audio core (mic → relay → speaker, barge-in, TTFA)
- Prompt given (excerpt): "Start task T14 (C-1, web client audio core) … capture-worklet.ts … capture.ts … player.ts (flush() stops every scheduled buffer at once; report the first chunk played) … vad.ts (energy VAD, thresholds in one constants block) … ws.ts (no audio before ready; typed events; vad_end and playback_started once per turn; interrupted → player.flush() within 100 ms; latest resume_update; close codes readable) … minimal page … action card stub (exact readback_text; only the latest pending) … dev-only ID token input … Ask me before adding any npm dependency."
- What I (Claude Code) did (web/ only; no new npm dependency):
  - **`audio/pcm.ts`** (pure, shared by the worklet and tests): a streaming linear-interpolation `Resampler` (state kept across 128-sample blocks), `floatToPcm16` (clamped, little-endian via DataView), `pcm16ToFloat`, and a `Framer` (exact 640-byte / 20 ms frames).
  - **`audio/capture-worklet.ts`:** the AudioWorkletProcessor, built separately by Vite (`?worker&url`, a self-contained 1.4 kB IIFE).
  - **`audio/capture.ts`:** getUserMedia with echo cancellation, noise suppression and auto-gain; streams always.
  - **`audio/vad.ts`:** an energy VAD with one `VAD` constants block and an adaptive noise floor.
  - **`audio/player.ts`:** a 24 kHz queue on one AudioContext; synchronous `flush()`; `interrupt(turn)` drops that turn's late audio; first chunk per turn reported on the performance clock (lead + outputLatency).
  - **`protocol.ts`:** types for every message in `contracts/ws-protocol.schema.json`, plus a parity test that compares the relay event list with the schema; readable close codes.
  - **`ws.ts` `RelayClient`:** `start` first; no audio before `ready`; typed `on()`; model audio to the current turn; `interrupted` → player first; latest resume handle; `vad_end` + `playback_started` once per turn; the token is used once and the `onopen` closure is dropped; an `onSend` hook that never sees `start`.
  - **`ui.ts`:** the action-card rules (pending replaces; superseded removes; refused/checking add notes; final states disable buttons) and the latency line.
  - **`main.ts`:** the page (Start/Stop, status, dev-only token field, typed text, latency line, Mic diagnostics, action card, raw event log). Removed the T00 placeholder test; `resolveJsonModule` on for the schema import.
  - **Tests:** 37 vitest tests (resampler length and values, PCM16 clamping and byte order, frame size, VAD thresholds and timing, player flush/interrupt/first-play with a fake AudioContext, ws ordering/once-per-turn/close codes/token, card rules, schema parity).
- Found on the way:
  - Vitest fails from Git Bash on Windows (MSYS path → two copies of vitest: "reading 'config'"); fine from PowerShell. Run web tools from PowerShell.
  - `@types/node` is not installed, so the parity test imports the schema JSON instead of reading it with `node:fs` (no new dependency).
- Live check with the human (Chrome, local relay on live_system_v5, real Firestore), 6 turns:
  - Spoken replies every turn; turn 4 gave a grounded answer (−31.2 dBm LOS, CAB-C14 splitter alarm).
  - Barge-in: `interrupted` at turn 1 and playback stopped.
  - `vad_end` + `playback_started` sent once in every turn; one `latency` event per turn with a client TTFA: 1.7 / 1.0 / 6.8 (tools) / 0.7→**6.4** / 1.0 / 7.2 s.
  - **Bug found and fixed:** in turn 4 a 180 ms blip while the tools ran became "the end of speech" (0.7 s instead of 6.4 s). The client now keeps speech segments and uses the latest one the relay transcribed; a test replays that exact timeline.
  - Mic noise floor about −41 dBFS in a quiet room.
- Key decisions + why: decision 51.
- Changed vs previous version: no prompt changed; docs/api.md §1 describes the web client's vad_end/playback_started behaviour.
- Measured effect: web lint/test/build pass (37 tests); pytest 513 passed; ruff clean. Live TTFA 0.98–1.7 s for answers without tools, 6–7 s with tools from the laptop (T18 re-measures on Cloud Run).
- Human review needed on / follow-ups:
  - (1) **Relay hop is wrong with a real mic** (16–125 ms): auto-gain room noise passes `METRICS_SPEECH_PEAK` = 1000, so the relay thinks you spoke until the reply. Relay follow-up: prefer the client's `vad_end` when present and raise the threshold (not done here: T14 must not touch src/kural/relay).
  - (2) ~~Spoken service IDs are misheard~~ **Corrected by the human:** the wrong IDs were deliberate test inputs, not recognition errors. Turn 3 shows the not-found path working live: an unknown ID → `get_service`/`run_diagnostics` returned not_found → "That service ID was not found. Could you please repeat the ID again?" (no invented data).
  - (3) Turn 6 took 7.2 s with no tool call (Live thinking time); T22 should track it.
  - (4) Confirm by ear that barge-in cut the audio immediately (the event arrived; the flush is synchronous).

### 2026-12-04 18:58 IST · T14 follow-up · VAD blips, one real vad_end per turn, barge-in timing (human review of the live log)
- Prompt given (excerpt): "VAD noise: many 100–200 ms speech segments … each send vad_end, so TTFA is measured from a noise … Add a minimum speech length (about 250–300 ms) … Send only one vad_end per user turn: the end of the last real speech segment before the reply starts … Barge-in evidence: on `interrupted`, log one client line with the time from the event to the end of player.flush() … Note for T22 … Note for later …"
- What I (Claude Code) did:
  - `VAD.MIN_SEGMENT_MS = 250` in the constants block: a shorter segment produces a `blip` event (logged as "vad blip ignored (N ms)"), never `speech_end`.
  - The client's single `vad_end` per turn is the end of the last real segment the relay transcribed (the transcript rule from 0b48235, now combined with the minimum length).
  - On `interrupted`, the client logs `barge-in: turn N playback flushed X ms after interrupted`, measured from the event's arrival to the end of `player.interrupt()`.
  - Local VAD lines in the event log now say "(local, not sent)", and sent messages start with "sent", so it is clear that only one `vad_end` per turn goes to the relay.
  - Tests:
    - VAD: a 200 ms blip vs a 300 ms segment.
    - VAD + client end to end on the turn-4 pattern (2.6 s sentence, 3 s of tools, 180 ms cough): exactly one `vad_end` at the sentence end, TTFA 6400 ms.
    - Barge-in flush time line.
- Key decisions + why: decision 52 (250 ms: "Hello." measured 350 ms live, so short words still count).
- Changed vs previous version: no prompt changed.
- Measured effect: web lint, 40 tests and build pass; pytest unchanged (no backend change).
- Notes (no change now):
  - **For T22:** turn 6 had client TTFA 7151 ms but `relay_first_audio_ms` 93. `METRICS_SPEECH_PEAK` = 1000 probably counts background noise (mic about −41 dBFS in a quiet room) as speech; check it with a noisy mic, and consider preferring the client's `vad_end` on the relay.
  - **For later (model/prompt behaviour):** in turn 4 Kural spoke the same answer twice, once after each set of tool calls (two `turn_complete`s with the same text). Log it; no change in T14.
- Second live check (14 turns, Tamil/Tanglish/English):
  - **Barge-in PASS:** turn 11 → "barge-in: turn 11 playback flushed 0.2 ms after interrupted" (target < 100 ms), and the reply was cut mid-sentence; "ஸ்டாப்." → "சரி, நிறுத்திட்டேன்."
  - One `vad_end` per turn; TTFA 1.0–2.3 s normal, 4.5 s and 10.3 s with tools (laptop).
  - **Regression found and fixed:** the barge-in word "ஸ்டாப்." measured only 140 ms through echo cancellation, became a blip, and turn 12 got `ttfa_ms: null`. Blips are now kept as a last resort: the latest real segment the relay heard, else the latest *transcribed* blip, else the latest real segment. A test replays turn 12 (TTFA 2007 ms); turn 4's untranscribed cough is still ignored.
  - Web lint, 41 tests and build pass.

### 2026-12-04 19:50 IST · T13/T14 fixes before T15 · stale vad_end on the relay; short barge-in words on the web
- Prompt given (excerpt): "Relay bug (metrics.py, T13): TurnTracker keeps _vad_end_client_ms across turns. In turn 12 the client sent no vad_end (playback_started ttfa_ms=null), but the relay reported ttfa_ms 6657 … Add a test that reproduces this exact case. Web VAD: the short real word 'ஸ்டாப்.' (~140 ms, a barge-in) was dropped as a blip … Add a test. Log these for later, no change now …"
- What I (Claude Code) did:
  - **Relay:** a client `vad_end` is now consumed by the next `playback_started`, whether used or not, so a turn without its own `vad_end` gets `ttfa_ms` null instead of being timed from the previous turn.
    - I first cleared it at turn start, but an existing test showed that a client may legitimately send `vad_end` before the relay opens the turn (transcription lag), so consume-once is the robust rule.
    - Test `test_a_turn_without_vad_end_gets_no_ttfa_from_the_previous_turn` replays the live numbers (turn 11: 165040.9 → 166609.1 = 1568.2; turn 12: 171697.9 with no vad_end → null, was 6657).
  - **Web:** already fixed in c9b260a, matching the human's first option. A transcribed blip is the fallback: latest real segment the relay heard, else the latest transcribed blip, else the latest real segment. The test replays turn 12 ("ஸ்டாப்.", 140 ms → vad_end 169691, TTFA 2007 ms); untranscribed noise (the turn-4 cough) is still ignored.
- Key decisions + why: consume-once instead of clearing at turn start (keeps an early vad_end valid).
- Changed vs previous version: no prompt changed.
- Measured effect: pytest 514 passed; ruff clean; web lint, 41 tests and build pass.
- Logged for later (no change now):
  - (a) The filler "ம்ம்." got an English reply ("I'm here if you have any other questions.") in a Tamil conversation (T14 run 2, turn 9): language choice for non-lexical input.
  - (b) `relay_first_audio_ms` is 0–94 ms in several turns: `METRICS_SPEECH_PEAK` = 1000 counts −41 dBFS room noise as speech (T22).
  - (c) Turn 4 tool time 11.9 s from the laptop (Firestore/ops-mock round trips): re-measure on Cloud Run in T18.
  - (d) The full pytest run took 31 min once (514 passed; normally ~20 s). The "hangs" seen since T12 are extreme slowdowns on Firestore-emulator tests, not deadlocks; investigate with `--durations` (T17/CI should set a per-test timeout).
- Incident: while cleaning up after the slow run I killed the human's own Firestore emulator on localhost:8085 (it matched my process filter) and restarted it with `gcloud emulators firestore start --host-port=localhost:8085`. It is a fresh in-memory instance (previous contents lost). From now on I filter test processes by PID/port, not by command name.

### 2026-12-04 20:04 IST · T15 · Firebase Auth sign-in (Google, any account), How-to-try box, typed-only mode
- Prompt given (excerpt): "Start task T15 (C-2, Firebase Auth sign-in) … firebase.ts … auth.ts (signInWithPopup, sign-out, onAuthStateChanged, getIdToken) … Gate the app … fresh ID token on each connect and reconnect; 4401 → getIdToken(true) and retry once; then back to sign-in … Remove the dev-only ID token field … The firebase npm package is approved." Mid-task addition: "Any Google account must be able to sign in … a short 'How to try' box … typed-text input must work without a mic … Cost guard: say what limits exist today … Propose (don't build yet) a per-user daily session cap for T21-lite."
- What I (Claude Code) did (web/ only; one new dependency, `firebase` 13.4.0, approved):
  - `firebase.ts`: options only from `VITE_FIREBASE_*`, with an error naming every missing variable.
  - `auth.ts`: an `AuthPort` over the SDK (Google popup with `prompt: select_account`, sign-out, `onChange`, `idToken(force)`); optional Auth emulator only in dev via `VITE_FIREBASE_AUTH_EMULATOR_HOST` (added to `web/.env.example` and CLAUDE.md).
  - `session.ts` `AuthedSession`: a fresh token on every connect/reconnect; on 4401 one forced refresh + retry (the budget resets at `ready`); a second 4401 → sign out + "Please sign in again"; Stop ends without retries.
  - `main.ts`: sign-in screen → main screen ("Signed in as …" on screen only, Sign out); no Start while signed out; the dev token field is removed.
    - **How to try** box on both screens: what Kural is, allow the mic, 3 sample lines, type instead, fictional data.
    - **No mic / permission denied** → "Mic: not available. Type your questions…", and the session stays usable through typed `text`.
    - The mic is not restarted after a 4401 retry.
  - `index.html`: description and minimal CSS.
  - **Tests:** 49 vitest tests (+8):
    - signed out → start blocked, nothing connects;
    - `start` carries the getIdToken token;
    - 4401 → exactly one forced refresh + one retry, then sign-in;
    - a 4401 after `ready` gets its own retry;
    - other closes are reported, not retried;
    - no token text in the event log;
    - `firebaseOptions` names missing variables;
    - the How-to-try content.
- Key decisions + why: decision 53. No account restriction: the relay already accepts any valid token for the project, and reviewers we don't know must be able to sign in.
- Changed vs previous version: no prompt changed. docs/api.md §1 documents the client auth flow.
- Measured effect: web lint, 49 tests and build pass (bundle 115 kB, 36 kB gzipped, with Firebase Auth); pytest 514 passed; ruff clean.
- **Live check** (Chrome, relay verifying real Google tokens, no emulator): signed in with Google; 12 turns in Tamil/English, including a full SR flow:
  - patch cord → van stock → diagnostics still LOS → proposal card "Raise a P2 service request to the fibre team for service SVC-88107 …";
  - "கரெக்ட்." refused by the guard;
  - "ஆமாம்." → committed SR-20001, spoken.
- **Cost guard (today):**
  - `MAX_WRITES_PER_SESSION` = 5 committed writes per session (guard), and `PENDING_ACTION_TTL_S` = 120.
  - Close code **4429 is documented in docs/api.md but not implemented**: nothing limits sessions, minutes or users.
  - Live sessions continue across `go_away` by resumption, so a session can run indefinitely.
  - Per-turn cost grows with the conversation (T13: ~0.2 → 2.5 US cents per turn).
- **Proposal for T21-lite (not built):**
  - A per-user daily cap, checked by the relay after token verification and before opening Live: a Firestore doc `usage/{uid_hash}_{YYYYMMDD}` with `sessions` and `seconds`, incremented in a transaction.
  - Over `MAX_SESSIONS_PER_USER_PER_DAY` (e.g. 10) or `MAX_SECONDS_PER_USER_PER_DAY` (e.g. 1800) → close **4429** with a readable message.
  - Plus a per-session hard stop at `MAX_SESSION_SECONDS` (e.g. 600), and a global kill switch `RELAY_ACCEPT_SESSIONS=false`.
  - New config in Settings/.env.example; tests on the emulator.
- Human review needed on / follow-ups (no change now):
  - (1) **False read-back mismatch:** Kural said the proposal in Tamil ("பைபர் டீமிற்கு ஒரு P2 சர்வீஸ் ரிக்வஸ்ட்") with the right values, but `readback.py` only knows "fibre team". Teach the matcher Tamil team words (பைபர்/ஃபைபர் டீம் → fibre, …), or keep insisting on a verbatim English read-back.
  - (2) **"கரெக்ட்" / "correct" is not an affirmation** in the guard's token list (data-models §4), so a natural yes was refused; adding it is a contract decision.
  - (3) Turn 7 ("ஓகே. இட்ஸ் டன்.") had no client VAD segment at all, so TTFA null (quiet speech); fine, but T22 should count null TTFAs.
  - (4) Not yet shown in this log: sign-out → sign back in (step 4 of the hand check).

### 2026-12-04 20:10 IST · T15 follow-up · Guard: "correct"/"கரெக்ட்" + negations; read-back matcher: Tamil team words (decision 54)
- Prompt given (excerpt): "Read-back matcher: YES, teach it Tamil team words (e.g. பைபர்/ஃபைபர் டீம், என்ஓசி, டிடிஎச், சிபிஇ + common spellings). Priority and SR/RA IDs stay strict … Guard affirmations: YES, add 'correct' and 'கரெக்ட்' … add negations: not, wrong, incorrect, தப்பு, தவறு … Update contracts/data-models.md §Guard, the code, docs/api.md if affected, and the tests in one commit; log it as a decision."
- What I (Claude Code) did:
  - **`guard_tokens.py`:** affirmations + `correct`, `கரெக்ட்`; negations + `not`, `wrong`, `incorrect`, `தப்பு`, `தவறு` (same change, so "not correct" refuses).
  - **`readback.py`:** a `TEAM_WORDS` table (English + Tamil script, spaced/dotted spellings). A team counts only when followed by "team" or the Tamil stem டீம, which covers டீமிற்கு/டீமுக்கு/டீம்-க்கு; the word boundary is a Tamil-safe lookbehind, not ``. Priority and SR/RA IDs unchanged (strict).
  - **Contract:** data-models §4 token lists and the read-back note. docs/api.md does not list tokens, so no change there.
  - **Tests (+30):**
    - accepted: "correct", "கரெக்ட்", "கரெக்ட், போடுங்க" (token level and full guard → committed);
    - refused: "not correct", "கரெக்ட் இல்ல", "wrong", "incorrect", "இது தப்பு", "தவறு", "that's wrong, sari" (token level; the first three also at guard level: refused, nothing written, still pending);
    - read-back: the real T15 transcript ("சர்வீஸ் SVC 88107 க்காக, பைபர் டீமிற்கு ஒரு P2 …") now matches; the same with என்ஓசி டீமிற்கு mismatches (missing fibre, conflict noc); 7 team spellings; "பைபர் கேபிள்" is not a team; P1-for-P2 and an extra SR ID still conflict in Tamil.
- Key decisions + why: decision 54 (the human's).
- Changed vs previous version: no prompt changed. live_system_v5 still lists a few example yes words; the guard's list is the authority.
- Measured effect: pytest 542 passed; ruff clean.
- Human review needed on: "not" is now a negation word, so phrases like "why not, go ahead" refuse (conservative by design); "தப்பு இல்ல" ("no mistake") also refuses. Add neutral phrases if these show up in T22.

### 2026-12-04 20:21 IST · T16 · Demo-grade UI panels (C-3 + C-4)
- Prompt given (excerpt): "Build exactly: header with status pill and mic button; conversation with language tags and interrupted marker; citations (a Tamil chat card must visibly say TA); action card for every state, committed shows SR ID or RA ID + post_check verified/not fixed; latency strip green <1000, amber <2500, red, hop breakdown, session p50; typed fallback; tool activity line. Keep T15 sign-in, How to try, typed-only mode. Debug log collapsed. Readable at 1080p and 390 px, no layout jumps. Tests cover the reducers. docs/api.md events timeline. No new npm dependency."
- What I (Claude Code) did: split the UI into pure reducers (`web/src/ui/status.ts`, `conversation.ts`, `citations.ts`, `action-card.ts`, `latency.ts`) and one DOM module (`layout.ts`) that builds a fixed skeleton once and re-renders each panel from state; moved the inline CSS to `web/src/styles.css` (fixed panel heights, 760 px breakpoint to one column); rewrote `main.ts` around a `UiState` updated per relay event; added `Player.onPlayingChange` / `playing` so the pill shows Speaking only while audio actually plays; push-to-talk sends zeroed frames while the button is up (the stream never stops, so the relay's turn detection still works); added an events timeline of one full S01 turn to `docs/api.md`.
- Key decisions + why: (1) reducers are pure functions of (state, event) so they're unit-tested without a DOM; (2) fixed-height scrolling panels so streaming text and partial transcripts never move the page during recording; (3) a source card is highlighted when Kural's spoken text names its doc ID, an ID in its title, or its type word (EN or Tamil), which shows judges which source the answer used without an extra LLM call; (4) the service ID in the header comes from a regex over transcripts (`SVC[\s-]?\d{5}`), with no new protocol field; (5) the action card's "verified" comes only from post_check flag `ok`, never from model text; (6) no new npm dependency, no UI framework.
- Changed vs previous version: no runtime prompt changed. `web/src/ui.ts` keeps only HOW_TO_TRY; the T14 card stub moved into `ui/action-card.ts`.
- Measured effect: web tsc + ESLint clean; Vitest 58 tests passing (14 new reducer tests + 1 player test); Vite build OK; ruff clean; full pytest 541 passed, 1 failed (`test_mock_contract.py::TestMockStockAdapter::test_service_type_filter`) in a 17.5 min run during a Firestore-emulator stall; that file re-run alone: 16 passed in 2.9 s (T16 changes no Python). Latency unchanged (UI only).
- Human review needed on: visual check at 1920×1080 and at 390 px (evidence rows 46–47); whether the source highlight rule is too loose or too strict on real answers; push-to-talk feel on a phone.

### 2026-12-04 22:05 IST · T17 · Deploy: relay + ops-mock on Cloud Run, web on Firebase Hosting
- Prompt given (excerpt): "Start task T17 (deploy everything). Use handoff/deploy-prompt.md … Relay: request timeout 3600 s and session affinity on, its own service account with roles/run.invoker on ops-mock plus only Vertex AI user + Firestore user, FIREBASE_AUTH_EMULATOR_HOST must NOT be set, ALLOWED_ORIGINS includes the web.app and firebaseapp.com origins. ops-mock not public; keep a way to open its /ui pages. Web built with VITE_RELAY_WS_URL = wss://<relay>/ws. TTL on pending_actions.expires_at if quick. scripts/deploy.sh all|relay|mock|web + PowerShell note. Prepare scripts, give me the exact commands; list every IAM/console step; full test suite at most once; no live model tests."
- What I (Claude Code) did: wrote `scripts/deploy.sh` (iam | mock | relay | web | ttl | urls | all) and the PowerShell wrapper `scripts/deploy.ps1`; `cloudbuild.yaml` (one image per Dockerfile, build SA `kural-build@`), `.gcloudignore`, `.env.deploy.example`, `firebase.json` (hosting `web/dist`, mic Permissions-Policy, cache headers), `.firebaserc`, `firestore.rules` (deny all browser access); `docs/deploy.md` (roles table, commands, ops-mock proxy for the demo, checks, rollback, cost, troubleshooting, evidence list); added `GET /health` on the relay (Cloud Run reserves some paths ending in "z") with a test and a docs/api.md line. Indu ran the commands; I verified the web build injects the cloud WS URL (no localhost left in the bundle).
- Key decisions + why: decisions 55–59 (private ops-mock + `gcloud run services proxy` on :8081 with `OPS_MOCK_PUBLIC_URL` pointing there; relay min 0 / max 3, request-billed; dedicated build SA and `--env-vars-file`, which replaces all env vars so no emulator host can survive, plus a post-deploy check; `/health`; deny-all rules, TTL, no re-ingest at deploy).
- Changed vs previous version: no runtime prompt changed (live_system_v5). TOOL_TIMEOUT_S=8 on Cloud Run until T18 re-measures.
- Measured effect: web.app loads, Google sign-in works, typed and spoken questions get spoken answers on the cloud stack (Indu, 4 Dec). ruff clean; relay WS tests 13 passed (incl. /health); the one full pytest run was still running at commit time (Firestore-emulator stall seen all day), result reported with the fix(relay) commit. Found on the first cloud session: the model called `run_diagnostics` twice with the same args 0.9 s apart (turn 3), so it spoke the same answer twice; follow-up fix proposed separately.
- Human review needed on: relay min-instances during recording (set 1, then back to 0); evidence screenshots 48–51.

### 2026-12-04 22:30 IST · T17 follow-up · Relay: dedupe repeated read-only tool calls in a turn (decision 60)
- Prompt given (excerpt): "why its repeating same answer twice" → "Relay dedupe, with one safeguard: clear the dedupe cache whenever a write commits (confirm_action → committed) or a post_check runs in the turn. After a remote fix, a new run_diagnostics must return fresh line state, not the cached pre-fix result. Add a test for that case. Commit T17 first, then this as a separate fix(relay) commit, then redeploy only the relay."
- What I (Claude Code) did: read the Cloud Run relay logs for the session: turn 3 had two `run_diagnostics` calls with identical args 0.9 s apart, each answered separately, so the model spoke twice. Added `kural.relay.tool_dedupe.ReadCallCache` (per turn, keyed by tool + sorted args), wired into `LiveSessionManager._run_tool`; `_send` clears it on a committed `action_update` (covers voice confirm, button confirm and late re-check commits); any write tool clears it too. New offline note prompt `duplicate_call_note_v1.md` (loaded from disk).
- Key decisions + why: decision 60. The duplicate response still answers the model's call id (the Live API needs every call answered); only the backend call is skipped.
- Changed vs previous version: live_system_v5 unchanged; new note prompt duplicate_call_note v1.
- Measured effect: 9 unit tests (repeat, concurrent repeat, different args/tool/turn, write clears, commit clears → fresh post-fix diagnostics, writes never deduped, errors not reused, cancelled first call) + 1 LiveSession test (repeat answered from the first; after a committed remote fix the next run_diagnostics is fresh); relay test files 30 passed; ruff clean. Cloud effect to check after the relay redeploy (no live model tests run).
- Human review needed on: whether the model now stays quiet or adds new info after a duplicate result (watch on the next cloud session).

### 2026-12-04 22:47 IST · T18 · Cloud smoke test (S01 Raise, S02 Fix) + guard Tamil-script yes/no (decision 61)
- Prompt given (excerpt): "T18 on cloud: S01 SR-20001 committed, S02 fix committed, no repeated answers. Two fixes needed: 1. Guard affirmations/negations miss English words that speech recognition writes in Tamil script … refused: "யா, கன்ஃபார்ம் பண்ணலாம்", "எஸ். கன்ஃபார்ம்.", "எஸ்." … Keep the rule that any negation wins. 2. Turn 7 said "System temporarily unavailable". Check Cloud Run logs … tell me which tool failed and why … Suggest the smallest fix … Don't change anything else."
- What I (Claude Code) did: added the Tamil-script forms to the guard lists (yes: எஸ், யெஸ், யா, கன்ஃபார்ம், கன்பார்ம், கன்ஃபார்ம்ட், டன், ஓக்கே, பண்ணலாம்; no: நோ, வெயிட், கேன்சல், ஸ்டாப், நாட், ராங், இன்கரெக்ட்), with tests, contracts/data-models.md §4 and decision 61 in one fix(relay) commit. Read the Cloud Run logs for session 7728…: at 16:59:19 UTC (relay turn 2) `get_service` + `run_diagnostics` ran in parallel against an ops-mock scaled to zero; Cloud Run started 2 instances and both requests took 6.9 s. The adapter's 3 s timeout + one 3 s retry ran out at ~6 s, so both tools returned `backend_unavailable` just before ops-mock answered (26.3 s). Every later call took 0.03–0.11 s.
- Key decisions + why: decision 61 (the transcriber writes English yes/no words in Tamil script; transliteration or an LLM in the guard were rejected). No code change for the cold start (as asked): proposed ops-mock `--min-instances=1` only while recording.
- Changed vs previous version: no runtime prompt changed (live_system_v5).
- Measured effect: S01 SR-20001 and S02 remote fix committed on Cloud Run; no repeated answers (decision 60 works). Warm ops-mock calls 0.03–0.11 s in-region (laptop: SR POST 4.6–8.4 s). Guard tests: 3 real refused transcripts now pass, "நோ, வெயிட்" / "கன்ஃபார்ம் பண்ண வேண்டாம்" / "நாட் கரெக்ட்" refuse; full pytest 558 passed, 1 failed: `test_metrics.py::test_grounded_only_when_search_knowledge_ran_and_retrieval_hops_add_up` (embed_ms 40 vs 80), which also fails without this change, so it came earlier (likely decision 60's dedupe). Not fixed here. ruff clean.
- Human review needed on: the failing metrics test; whether "யா" (a short token) is safe as a yes; "நோ ப்ராப்ளம்" in Tamil script now refuses (safe side) unless added to the neutral phrases; set ops-mock min-instances to 1 before recording and back to 0 after.

### 2026-12-05 IST · T19 · Sheets ServiceRequestAdapter (decision 62)
- Prompt given (excerpt): "Start task T19 (Sheets ServiceRequestAdapter) … sheets_client.py: async wrapper via asyncio.to_thread; 3 s timeout; one retry on 429/5xx … create with an idempotency-key lookup; SR IDs that stay readable in the demo (state the scheme you use); a deep link to the row; list_open by service or cabinet and status … scripts/sheets_setup.py … --reset … tests: the contract suite on an in-memory fake, plus @pytest.mark.live on the real sheet … add SR_BACKEND=sheets and SHEETS_SPREADSHEET_ID to the relay … Also fix the failing test … in a separate test(relay) commit."
- What I (Claude Code) did: `adapters/sheets_client.py` (ADC + spreadsheets scope, `asyncio.to_thread`, own `httplib2.Http` per call with ADAPTER_TIMEOUT_S / ADAPTER_WRITE_TIMEOUT_S, one retry on 429/5xx; appends only on 429), `adapters/sheets_service_requests.py` (`SheetsServiceRequestAdapter`), `adapters/sheets_setup.py` + `scripts/sheets_setup.py [--reset]`, factory `SR_BACKEND=sheets`; tests: contract suite on `tests/adapters/sheets_fake.py` + 11 adapter/client tests + the same contract suite `@pytest.mark.live` on the real sheet. Deploy: `SR_BACKEND` / `SHEETS_SPREADSHEET_ID` passed to the relay (deploy.sh refuses sheets without an ID); .env.example, .env.deploy.example, docs/api.md §5, docs/deploy.md. Added dependency `google-api-python-client` (approved stack). Separate commit `test(relay)`: the metrics test now sends two different searches, since decision 60 answers an identical second call from the cache.
- Key decisions + why: decision 62. SR ID scheme `SR-<20000 + data row>` (row 2 = SR-20001): readable, points at its row, matches ops-mock numbering, `--reset` restarts it. Values written RAW. Service IDs validated through the NetworkOpsAdapter (ops-mock stays the service directory, stock and netops backend).
- Changed vs previous version: no runtime prompt changed (live_system_v5).
- Measured effect: fake suite 17 passed; live contract suite 6 passed on the real sheet (52.8 s from the laptop, ~8 creates; in-region is expected to be far faster: re-measure `adapter_ms` on Cloud Run). Full pytest (once): 575 passed, 1 failed: `test_factory_rejects_backends_not_built_yet` still expected SR_BACKEND=sheets to be unbuilt; updated (now expects the missing-ID error), tests/adapters re-run 49 passed. ruff clean.
- Human review needed on: run `scripts/sheets_setup.py --reset` (the live test left ~8 SR rows); add `SR_BACKEND="sheets"` + `SHEETS_SPREADSHEET_ID` to your `.env.deploy`; known limits: `get_service.open_requests` and ops-mock `/ui/service-requests` don't see Sheets SRs; Sheets latency on Cloud Run vs WRITE_TOOL_TIMEOUT_S (watch for `checking`).

### 2026-12-05 10:20 IST · T16 polish · UI polish and Kural logo (decision 63)
- Prompt given (excerpt): "UI polish so the web app looks like a finished product (for the public reviewer link and the 1–2 min demo video) … Kural logo (original work): an SVG mark that combines a voice waveform with the Tamil letter "கு" … wordmark "Kural" with "குரல் · voice for field engineers" … favicon (SVG + 32 px PNG) … one consistent colour palette as CSS variables … system font stack that renders Tamil well … styled empty state … status pill pulse while listening; respect prefers-reduced-motion … keep the T16 elements, sign-in, typed mode and Debug toggle … no layout jumps … WCAG AA … No UI framework. No new npm dependency."
- What I (Claude Code) did: drew the logo by hand as SVG: `web/public/kural-mark.svg` (teal→blue tile, waveform bars either side of கு), `kural-logo.svg` (mark + wordmark + tagline), `favicon.svg` (simplified for 16–32 px) and `favicon-32.png` (rendered from favicon.svg with headless Edge, no new tool). Rewrote `web/src/styles.css` around CSS variables (surfaces, ink/muted, brand, ok/warn/bad status colours, radius, shadow, spacing scale), kept every existing class name. `layout.ts`: header brand block (logo, "Kural", "Thendral Connect · Field Assist"), visit chip instead of rewriting the title, pill dot (pulses while listening/connecting), conversation empty state, an empty action-card slot that keeps its space, Sources/latency empty hints, a fictional-operator footer. `main.ts`: sign-in card (logo, operator, one-line value statement, Google button) above the How-to-try box; mic `aria-label` now follows the button state. `index.html`: favicons + theme colour.
- Key decisions + why: decision 63. System fonts only (no web-font download; asked first per the prompt, so none loaded). The empty action-card slot reserves its height so a new card never pushes the sources down mid-answer; the conversation height follows the window (`100dvh`), not the content. Fixed an older CSS clash: the header's `.user` rule also matched user bubbles (`bubble user`), making them flex and muted; it is now scoped to `.bar > .user`.
- Changed vs previous version: no runtime prompt changed (live_system_v5). No protocol, contract or test change; no new dependency.
- Measured effect: `npm run lint` clean, `npm test` 58 passed, `npm run build` OK (CSS 13.8 kB, 3.8 kB gzip). All text/background pairs checked against WCAG AA (lowest 4.76:1 for the input placeholder; body text 7–14:1). Visual check with headless Edge at 1920×1080 and in a 390 px iframe (main, empty state, sign-in), using a temporary sample-data page that was deleted before commit. Note: vitest on Windows fails every suite with "Cannot read properties of undefined (reading 'config')" when the shell's cwd is `d:\…` (lower-case drive) and passes from `D:\…`: two copies of vitest get loaded. Run web tests from PowerShell (`Set-Location D:\AIProjects\GCP\kural-agent\web`).
- Human review needed on: the logo's கு is SVG text, so it renders with the viewer's Tamil system font (Nirmala UI / Noto Sans Tamil / Tamil Sangam MN): check it on a phone; redeploy web and capture E53/E54.

### 2026-12-05 IST · P-6 · live_system_v6 (senior-engineer persona), default via config (decision 64)
- Prompt given (excerpt): "Create prompts/live_system_v6.md from v5 (don't edit v5). Goal: Kural sounds like an experienced senior field engineer … lead with the insight (diagnosis + why, sources with dates and types), then ONE next step, then offer the action … propose the SR right away … less narration … each safety warning once per session … keep v5's read-back rule, one short sentence allowed before it … after a fix say before → after, then 'second visit thevai illa' … Keep every v5 safety and action rule unchanged. Make v6 the default … run S01 and S02 typed with v5 and v6, compare side by side, confirm the read-back check."
- What I (Claude Code) did: new `prompts/live_system_v6.md` (v5 untouched; changes only in persona/voice-style, the read-back lead-in sentence and the post-fix wording); default `prompt_live_system` = `live_system_v6` in config.py, `.env.example`, `.env.deploy.example`, tests/shared/test_config.py. Ran `scripts/ws_cli.py --text` on two local relays (v5 on :8095, v6 on :8096; Auth emulator + existing Firestore emulator/ops-mock; tool timeouts raised locally to 20 s because the first parallel run hit the 3 s limit, cold start).
- Key decisions + why: decision 64. "Safety once per session" and "propose the SR in the same turn" are the only places v6 loosens v5 wording; the yes is still required and the guard/duplicate rule still apply.
- Changed vs previous version: v5 → v6 (new file). Diff summary: persona + mirror register; lead with diagnosis/evidence; proactive SR; one ack; numbers spoken naturally; safety once; read-back lead-in allowed; fix result before → after + "second visit thevai illa".
- Measured effect (typed, one run each, noisy, NOT a statistical comparison):
  - S01 v5: "-31.2 dBm, adhu LOS. Drop cable mattum illa, patch cord connection-ayum check pannunga." → after "confirm" it proposed; read-back = "Raise a P2 service request to the fibre team for service SVC-88107: Fibre cut or high attenuation causing ONT LOS. Confirm?" (word for word, readback check matched=true).
  - S01 v6 (run 1): "Fibre cut or bend irundha dhaan LOS red light varum, remote-a fix panna mudiyadhu. Fibre team-ku P2 SR podalama?" → proposed in the same turn (proactive SR works); read-back word for word: "Raise a P2 service request to the fibre team for service SVC-88107: … Confirm?" (readback check matched=true, no missing/conflicts). Run 2: "Optical power -31.2 dBm, adhu LOS. Fibre team-ku P2 SR podalama?", then after the yes it said its own wording ("Cabinet ID system-la match aagala … P2 SR podren: … Confirm pannalama?") and **no pending action appeared** (no action_update), so nothing could be confirmed. Needs a look.
  - S02 v6 (run 1): proposed the Wi-Fi change, read-back word for word ("Set the Wi-Fi of SVC-88112 to the 5 GHz band. Confirm?", readback=True), committed RA-0002, then "Fixed. It's now on the 5 GHz band, channel 36, with only 2 neighbours. Second visit thevai illa." (before → after only partly: the "before" 14 neighbours was not said). S02 v5 transcript was lost (that run hit the cold-start tool timeouts); the S02 rerun is invalid for both versions because RA-0002 had already moved the mock line to 5 GHz (no congestion left; v5: asked what to do, v6: "no interference").
  - Not demonstrated: the lead sentence joining NOC chat + August ticket with dates. In both S01 v6 runs the model answered from get_service/diagnostics before `search_knowledge` returned (cold embed 2–6 s from the laptop), so the cabinet evidence was not in the reply. v5 shows the same race. Latency/grounding, not wording, is the limit here.
  - Tests: only tests/shared/test_config.py + test_prompts.py (no code change beyond the default); full suite not run (usage).
- Human review needed on: re-run S01/S02 on Cloud Run (warm ops-mock; reset the mock line state first) and listen for the evidence-joined lead sentence; the S01 v6 run-2 spoken read-back without a pending action (does v6's "SR podren:" lead-in invite the model to paraphrase instead of calling propose?); the model speaking before search_knowledge returns.

### 2026-12-05 18:35 IST · Demo prep · VAD silence passed to Cloud Run; prompt pin found
- Prompt given (excerpt): "its not listening while I say … behaves rude. friendly helping mode venum"
- What I (Claude Code) did: found the cloud relay still on `live_system_v5` (`.env.deploy` pinned it; v6 was never live) and `VAD_SILENCE_MS` not passed by `scripts/deploy.sh` (Cloud Run used the 500 ms default). Added `VAD_SILENCE_MS` to the relay env block (default 500) and `VAD_SILENCE_MS="900"` to `.env.deploy.example`.
- Key decisions + why: 900 ms end-of-speech silence so a pause mid-sentence does not end the engineer's turn (costs ~0.4 s of TTFA); v6 persona to be deployed via `.env.deploy`.
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (to be checked on the next cloud run).
- Human review needed on: TTFA after the change; whether v6 sounds friendlier on the cloud.

### 2026-12-05 19:40 IST · T16 polish · App logo matches the prototype logo (decision 65)
- Prompt given (excerpt): "In prototype kural logo is nice.. in UI its different"
- What I (Claude Code) did: replaced `web/public/kural-mark.svg` (header, empty state) with the `docs/assets/logo/kural-icon.svg` design, rebuilt `kural-logo.svg` (sign-in) as mark + "Kural" + amber குரல் + tagline, redrew `favicon.svg` as a simplified bubble + three bars and re-rendered `favicon-32.png` with headless Edge. No TS/CSS change; gradient ids prefixed `kural-`.
- Key decisions + why: same art as the deck and docs; the Tamil word uses #D97706 (darker than the deck's #F59E0B) so the large text stays ≥ 3:1 on white; the fork is dropped in the favicon because it is unreadable at 16 px.
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (checked visually on the local sign-in page and a 16/32/44/56 px preview sheet).
- Human review needed on: the header after sign-in on a phone; redeploy web and re-capture E53/E54.

### 2026-12-05 19:55 IST · T16 polish · Stacked sign-in logo
- Prompt given (excerpt): an image of the prototype logo: icon on top, "Kural" below, amber "குரல்" below that.
- What I (Claude Code) did: `web/public/kural-logo.svg` is now the stacked lockup (200×236, centred); `main.ts` img size/alt updated; `.signin-logo` width 9.5 rem. Tagline removed from the logo (the card's lead line already says it).
- Key decisions + why: match the prototype exactly; header stays horizontal (mark + "Kural") because a stacked logo does not fit the bar. Decision 65 row updated.
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (checked on the local sign-in page).
- Human review needed on: redeploy web and re-capture E53.

### 2026-12-05 20:10 IST · T16 polish · UI colours from the logo (decision 66)
- Prompt given (excerpt): "UI can use same colors for the borders and headers to make it more attractive"
- What I (Claude Code) did: `web/src/styles.css` only. Palette variables moved to the logo colours (brand-gradient, brand-fill, brand-line, indigo, amber); gradient border (padding-box/border-box, keeps the rounded corners) on `.bar`, `.col`, `.signin-card`, `.how-to-try`; `h2` in brand colour with an amber marker; mic and Google buttons use the cyan→indigo fill; teal edge on agent bubbles; help/debug boxes get a brand left edge; hard-coded blues replaced by variables.
- Key decisions + why: button fill uses only the two darker gradient stops so white text stays ≥ 4.5:1; text colours checked against their backgrounds (brand on brand-soft ≈ 4.6:1, teal on white ≈ 5.5:1, brand-strong on white ≈ 7:1).
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (checked locally at 1280×800 and phone width).
- Human review needed on: the signed-in screen on the cloud with live states (listening/speaking pills, action card); redeploy web and re-capture E53/E54.

### 2026-12-05 20:45 IST · T24 DOC-1 (part 1) · Judge-facing README
- Prompt given (excerpt): "check the status I have 4 hrs to submit" → "Yes, start README"
- What I (Claude Code) did: replaced the README stub with every section it listed: live link, headline results table, target user and setting, operational friction, Know/Raise/Fix, architecture diagram + component table, action execution path, PowerShell quickstart, deploy, commercial viability, tools and the GenAI vs human split, repo map, safety, known limitations. Checked every relative link resolves.
- Key decisions + why: only measured numbers in the results table, each with its source (eval-report, spike-report, prompt-log); unmeasured items (voice-scenario task completion, judge scores, Cloud Run TTFA with tools) are stated as not measured. Local quickstart signs in with real Google (no Auth emulator config exists in firebase.json). ChatGPT listed because it assisted the gold review (offline). Demo video and LinkedIn links left as "added at submission".
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (docs). Test counts quoted from today's run: pytest 525 passed / 51 skipped; web 58 passed.
- Human review needed on: add the video and LinkedIn links; the GenAI vs human split wording; a fresh-clone quickstart try if time allows.

### 2026-12-05 21:15 IST · P-7 · SR IDs spoken digit by digit: `say_id` + live_system_v7 (decision 67)
- Prompt given (excerpt): "SR confirmation to be read letter by letter its plays as twenty thousand and one"
- What I (Claude Code) did: `guard.say_id()` spells an ID one character at a time (letters as letters, digits as English words, groups split at "-"); `_conclude` adds `say_id` to the committed `confirm_action` result; `outcome_text` includes it, so the late-result note and the UI-confirm note carry it; the `duplicate_open_sr` instruction says how to speak the open SR's ID. `CommittedResult.say_id` (optional) in models.py; contracts/data-models.md example updated. New `prompts/live_system_v7.md` (v6 untouched) and default `PROMPT_LIVE_SYSTEM=live_system_v7` (config, .env.example, .env.deploy.example, test_config).
- Key decisions + why: decision 67. The spelling is built in code, so the model only has to repeat a string; v6 already asked for IDs digit by digit and the model still said "twenty thousand one".
- Changed vs previous version: live_system_v6 → v7. Diff: the "numbers" rule now says IDs are not numbers, with two examples; after `committed`, say the ID exactly as `say_id` spells it, in every language. Everything else unchanged.
- Measured effect: tests: 5 new `say_id` cases + committed result, late note and duplicate instruction assertions; full pytest 530 passed, 51 skipped; ruff clean. Voice effect not yet heard: check one SR on the cloud after the relay redeploy.
- Human review needed on: listen to one SR and one remote fix on the cloud (Tamil and English reply); whether the model now also spells the service ID in the read-back (fine, but slower).

### 2026-12-05 21:40 IST · Demo prep · Repeated sentences: answer parallel tool calls together (decision 68)
- Prompt given (excerpt): "last time it repeated content"
- What I (Claude Code) did: read the stored turns of the two latest cloud sessions. The SR ID was spoken as "S R, two zero zero zero one" (decision 67 works). The Wi-Fi turn said "To fix the congestion on the 2.4 GHz band, I am proposing to switch the Wi-Fi to the 5 GHz band." three times before the read-back; the recording rehearsal repeated a whole answer (turns 29–30). Cause in `live_session.py`: each function call of a multi-call `tool_call` message was answered with its own `send_tool_response` as soon as it finished, which lets the model speak after each answer. Now `_run_tool` returns the response and `_answer` sends all responses of one message together (cancelled calls left out); answer tasks are cancelled with the tool tasks on reconnect.
- Key decisions + why: decision 68. Code, not prompt: when the model is woken up is decided by when the relay answers.
- Changed vs previous version: no prompt file changed (live_system_v7).
- Measured effect: 2 new tests (two staggered calls → one batch with both ids, `tool` events still per call; a cancelled call is left out of its batch; the first failed before the change); full pytest 532 passed, 51 skipped; ruff clean. Cloud effect to hear after the relay redeploy. Not explained yet: the same session also called `propose_remote_fix` twice (13 s apart, identical; the guard returned the same pending action, decision 46).
- Human review needed on: one Wi-Fi fix and one SR on the cloud after the redeploy: any sentence said twice?

### 2026-12-06 00:45 IST · T24 DOC-1 (part 2) · tool-usage.md and eval-report.md from measured facts
- Prompt given (excerpt): "Yes, fill both"
- What I (Claude Code) did: `docs/tool-usage.md`: "What it did" for every tool from the code, deploy and logs; Google Antigravity removed (not used); ChatGPT listed (offline gold review only); a who-did-what section. `docs/eval-report.md`: summary filled only with measured values and their sources (Recall@5 on the reviewed gold, spike TTFA / noise / barge-in, browser flush, cost per turn, post-check coverage, read-back matches), "Not measured" elsewhere; prompt iterations v1 → v7 with their measured effect; failures and known gaps. While checking, found the eval judge harness was never built (only `prompts/eval_judge_v2.md`), so README and tool-usage now say so; README test count updated to 532.
- Key decisions + why: no invented numbers; unmeasured rows stay visible as "Not measured" so a judge sees the gap.
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (docs).
- Human review needed on: the who-did-what wording; CLAUDE.md §2 still describes the eval module as planned (replay + judge).

### 2026-12-06 08:00 IST · P-8 · live_system_v7 → v8: say Guindy as "Gindi" (decision 69)
- Prompt given (excerpt): "I want to change pronunciation of guindy or change the area as velachery from records..."
- What I (Claude Code) did: new `prompts/live_system_v8.md` (v7 untouched) with one rule under "Language and script": Chennai area names said the local way (Guindy = "Gindi" / கிண்டி, Velachery, Adyar), Tamil script in Tamil replies, "Gindi" in Tanglish/English. Default `PROMPT_LIVE_SYSTEM=live_system_v8` (config, .env.example, .env.deploy.example, test_config).
- Key decisions + why: decision 69: prompt rule instead of moving the scenario's data to Velachery (re-ingest) a day before the deadline.
- Changed vs previous version: v7 → v8, one added line; everything else unchanged.
- Measured effect: tests/shared 55 passed. Pronunciation to be heard on the cloud after the relay redeploy (DTH re-recording).
- Human review needed on: listen to "Gindi" in the DTH take; if it still says "Gwin-dee", typing the question also works.

### 2026-12-06 09:00 IST · P-9 · live_system_v8 → v9: say "Van eleven", not "Velan" (decision 70)
- Prompt given (excerpt): "van is coming back velan" → "have u redeployed with velan fix"
- What I (Claude Code) did: new `prompts/live_system_v9.md` (v8 untouched) with one rule under "Language and script": van locations (VAN-07, VAN-11) are said "Van" + number in every language, வேன் 11 in Tamil script, never another word. Default `PROMPT_LIVE_SYSTEM=live_system_v9` (config, .env.example, .env.deploy.example, test_config).
- Key decisions + why: decision 70.
- Changed vs previous version: v8 → v9, one added line; everything else unchanged.
- Measured effect: tests/shared 55 passed. To be heard in the DTH re-recording after the relay redeploy.
- Human review needed on: "Van eleven" in the DTH take.

### 2026-12-06 11:40 IST · DOC-1 (part 3) · Cloud Run measurements, screenshots, as-built architecture
- Prompt given (excerpt): "I have till 12 hours. do u want to fix any" → "yes please" (docs and evidence only, no runtime change or deploy)
- What I (Claude Code) did: new read-only `scripts/cloud_metrics.py` (+ `tests/test_cloud_metrics.py`) that summarises the `turns`, `sessions` and `pending_actions` docs the relay wrote on Cloud Run; eval-report gets a "Cloud Run sessions" section and updated summary rows (TTFA, task-completion proxy, read-back fidelity, cost); README results table and limitations use the cloud numbers and show five screenshots from the final takes (E52–E57 in `docs/screenshots/`, evidence-log updated); `docs/architecture.md` marked as built, with measured non-functionals, failure modes and limitations; eval-report prompt table extended to v9; design document regenerated with the cloud numbers.
- Key decisions + why: measure from the real sessions already stored instead of running a new eval a few hours before judging; no code on the runtime path changed and nothing was deployed (freeze).
- Changed vs previous version: no prompt file changed.
- Measured effect (Cloud Run, 4–6 Dec, 211 turns / 48 sessions): TTFA p50 / p95 no tools 1.65 / 4.11 s (n = 74), with tools 3.04 / 6.63 s (n = 92), confirmation 2.76 / 3.51 s (n = 31); search 243 ms, get_service 169 ms, diagnostics 130 ms p50; 33 of 48 sessions resolved (16) or escalated (17); read-back matched 23 of 34; cost 1.24 US cents per turn p50. The test found a nearest-rank percentile off-by-one (Python rounds 19.5 to 20) before any number was published; fixed with `math.ceil`. `sessions.writes_committed` stays 0 on the deployed relay (the counter is not persisted at session close), so committed actions are counted from `pending_actions` instead. pytest 535 passed; ruff clean.
- Human review needed on: the session counts include rehearsals and partial tests (a lower bound, said so in the report); the `writes_committed` counter as a follow-up fix after judging.

### 2026-12-13 IST · T22 (extension) · Voice-scenario eval on real voices; README refresh
- Prompt given (excerpt): "check the readme. few comments says that not done as time is not available" → "dont have the remote copy touched unless tested well. I want existing setup safe and to be rolled back when ready" → "Full re-run (A)"; plus Gemini's README review ("validate and incorporate suitable") and "The event is Build with Gemini so remove references for Promptwar".
- What I (Claude Code) did:
  - Safety net first: local tag `submitted-2026-12-06` (= GitHub `main`), all work on the local branch `eval-voice`, live Cloud Run revisions recorded with one-command rollbacks (local note, not in git). Nothing pushed or deployed.
  - `src/kural/eval/voice_session.py` (real-time PCM streaming with an open-mic tail, typed turns, per-turn event collection) and `src/kural/eval/voice.py` (scenario model, checks in code, scenario outcome, Gemini judge with the start-of-scenario service record and diagnostics as tool context, failure reasons, report block, `--resume`, `--from-raw`); `scripts/copy_kb_to_emulator.py` (read-only copy of the knowledge base into the emulator).
  - 26 scenarios appended to `data/eval/voice_scenarios.yaml` from 36 recorded clips (two voices, three sets), mapped by transcribing the clips with Gemini Flash; V01 untouched; noisy copies at 10 dB with `scripts/mix_noise.sh` (gitignored, like the clips and the raw runs).
  - Ran 54 scenario runs (quiet + noisy) against a local relay (prompt v9, real `gemini-3.8-live`) on the Firestore and Auth emulators, re-seeded before each scenario. The first full run crashed on a dropped judge connection with no results saved; the harness then got per-scenario saving, judge retries and `--resume`, and the full run was repeated.
  - Report: generated block + hand-written interpretation in `docs/eval-report.md`; summary rows filled (task completion, intent/tools, grounded, language match, unconfirmed writes).
  - README: event name fixed (Build with Google Gemini, Hack2skill; PromptWars removed here and in CLAUDE.md), team row, "Why Kural stands out", "Try it in 60 seconds" with IDs that work on the live data (Gemini's SVC-88112 / C-14 examples would hit an already-fixed line and an open SR), headline table trimmed to 6 rows with the full table folded, read-back limitation explained, "not built in time" lines replaced with the voice-eval results, test count, quickstart lines for the eval.
- Key decisions + why: decisions 71 (eval design: local emulators, outcome-level checks, judge context) and 72 (scenarios and strict facts, no loosening after results). Gemini's PromptWars-only items (state name, Antigravity) not applied: the event is Build with Google Gemini.
- Changed vs previous version: no runtime prompt changed (live_system_v9); `tests/eval/test_voice_scenarios.py` accepts `action: any`.
- Measured effect: voice eval (26 scenarios × quiet / noisy, 103 judged turns): no write without a spoken yes 50/50 and 53/53; right outcome 27/27 and 26/27; fixes reported honestly 17/17; tools called 93 % / 86 %; grounded 90 % / 89 %; answer has every expected fact 68 % / 66 %; language match 76 % / 75 %; strict task completion 48 % / 44 %. 34 of 46 failure reasons are a missing expected fact. Two noisy mishearings were handled safely ("SVC 88126" → "88226": "ID not found, say it again"; "mesh node" → "snow": "not in the documents"). Script drift seen: Malayalam and Devanagari words in Tamil replies. The three "Try it" sentences work typed from a fresh seed (Know answer with the NOC chat and August ticket; RA-0001 reboot committed, post-check ok; P1 cabinet SR-20001). Tests: harness tests found two of my own bugs before any real run (superseded-cancel counted as a cancel; nearest-rank percentile in cloud_metrics earlier); pytest 550 passed, 51 skipped; ruff clean.
- Human review needed on: the strict facts in `voice_scenarios.yaml` (they decide the task-completion rate); whether to fix the three findings in a prompt v10 after judging; consent of the two speakers for automated testing through Gemini.

### 2026-12-13 IST · Extension · Evaluator guide; live Wi-Fi sample restored
- Prompt given (excerpt): "do we have instruction to evaluator how t to test the application" → "Yes" (to: write the guide, reset SVC-88112's line in the live database)
- What I (Claude Code) did: new `docs/evaluator-guide.md` (sign in, mic or typed input, the Know / Fix / Raise flows with lines that work on the live data, what each panel shows, how to try to break it: interrupt, say no, unclear yes, a question not in the documents, a wrong ID; what is expected with shared demo data; links), linked from the README links table and the "Try it" section. Reset only `mock_line_state/SVC-88112` in the project Firestore to its seed (2.4 GHz channel 6, 14 neighbours) so the in-app "How to try" Wi-Fi sample works again; the previous value is saved locally for reversal.
- Key decisions + why: a targeted data reset instead of changing the in-app sample (that would need a web deploy during judging).
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (docs and one data document).
- Human review needed on: the guide's wording; repeating the SVC-88112 reset if evaluators run the Wi-Fi fix (it moves the line to 5 GHz each time).

### 2026-12-13 IST · Extension · Evaluator guide: duplicate SRs and backup Raise lines
- Prompt given (excerpt): "if already SR is created as SR20001 another one will not create.. then how evaluator can test it" → "Yes, update and push"
- What I (Claude Code) did: tested on the local stack (emulators, local ops-mock and relay, prompt v9, typed): the C-16 cabinet line raises an SR once and the second try gets "SR already open"; two backup lines on other services both raised SRs (SVC-88127 dish, P3 to DTH with a safety line; SVC-88115 not in the documents, then P3 to the NOC). Added them to `docs/evaluator-guide.md` with an explanation of the duplicate check, and a note that the team closes demo SRs between rounds.
- Key decisions + why: explain the duplicate refusal as the guard working, and give lines on other services, instead of loosening the duplicate rule (decision 49).
- Changed vs previous version: no prompt file changed. The first dish wording ("ippo align pannalaama?") gave only the safety advice and no SR, so the guide uses the wording that asks for an SR.
- Measured effect: 3 of 3 Raise lines committed on the local stack; the duplicate refusal was seen on the repeat.
- Human review needed on: closing evaluator SRs in the Sheet between judging rounds.

### 2026-12-13 IST · Extension · Challenge checklist (Problem Statement 1)
- Prompt given (excerpt): "Should we have the problem statement Captured in Repo -- Problem statement 1" (brief pasted) → "Yes, write and push"
- What I (Claude Code) did: new `docs/challenge.md`: every requirement of the brief (the four "you decide" items, the eight key capabilities, the five demo items, measurable value, the bonus) mapped to what Kural does and the evidence (eval report, spike report, ROI, screenshots, contracts), with the gaps stated; the brief itself quoted in Part 2. Linked from the README. All relative links checked.
- Key decisions + why: state gaps (sub-second only for barge-in, strict task completion 48 % / 44 %, language match ~75 %, bonus designed but not built) rather than claim full coverage.
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (docs).
- Human review needed on: wording of the gaps.

### 2026-12-13 IST · Extension · Raise and Fix sequences, step by step
- Prompt given (excerpt): two sequence diagrams (Raise, Fix) from the design document: "shall we add it in design with detailed explanation and publish in Github?" → "Yes, add and push"
- What I (Claude Code) did: checked both diagrams against the code and the guard contract, then added `docs/architecture.md` §5.1 Raise and §5.2 Fix as Mermaid sequences with a step table each (what happens, which guard rule applies, why). Linked from the README and `docs/challenge.md`.
- Key decisions + why: Mermaid instead of the images (renders on GitHub, reviewable text, one source of truth). Corrected five details from the images: the fix is `set_wifi_band` (band 5), not "switch_5ghz_ch36"; the open-SR check and the proposal are separate steps and the guard re-checks duplicates at propose time; open SRs come from the SR adapter (Sheets); a failed fix proposes an SR with a rule-based priority, not always P2; an uncertain write is re-checked with the same key after the one retry (decision 47).
- Changed vs previous version: no prompt file changed.
- Measured effect: n/a (docs).
- Human review needed on: the step tables' wording.
