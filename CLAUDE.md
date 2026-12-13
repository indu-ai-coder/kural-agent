# CLAUDE.md: Kural Voice Field-Service Agent

> "Kural" (குரல்) means "voice" in Tamil. This is an entry for Build with Google Gemini (Hack2skill), challenge "Voice-Powered Enterprise Knowledge & Decision Agent".
> Claude Code reads this file automatically. Read it fully before starting any task.

## 1. Overview
Kural is a real-time, voice-to-voice **AI Knowledge & Decision Agent** (the Challenge 1 wording) for **telecom field engineers** of "Thendral Connect", a fictional broadband and DTH operator in Tamil Nadu (Chennai South zone, `CHS`). An engineer fixing fibre broadband (FTTH), home Wi-Fi or DTH TV at a customer's home, a street cabinet or a pole has their hands busy, is often in street noise or a van, and speaks **Tamil, Tanglish or English**. Kural covers three use cases (decisions 21–22):
1. **Know:** understands speech, including mid-sentence interruptions, through the **Gemini Live API (native audio) on Vertex AI**, and retrieves and combines knowledge from SOPs, device manuals, past trouble tickets, NOC/field-team chats and the KMS wiki, **across languages**, answering in the user's language with sources on screen.
2. **Raise:** creates a **service request (SR)** for a back-office team after a spoken read-back and confirmation.
3. **Fix:** runs read-only diagnostics and, after confirmation, a **remote fix** through the network operations API; the relay re-checks the service afterwards and Kural reports whether it worked (or proposes an SR).

Actions go through adapters: a mock API first, then **Google Sheets** as the real system for service requests and van stock. Remote fixes always use the mock Network Ops API (there is no real network). Customers are identified **only by service ID**: no names, phone numbers or addresses anywhere.

Judging covers a working video demo, detailed docs, a LinkedIn post and **this repo**. Code quality and docs count.

## 2. Architecture summary
- **web/**: static TypeScript app on **Firebase Hosting**. AudioWorklet mic (16 kHz PCM16) and playback (24 kHz). Panels for transcript, citations, action card and latency. **Firebase Auth** sign-in.
- **relay** (`src/kural/relay`): FastAPI WebSocket service on **Cloud Run**. Holds one **Gemini Live session per client**, dispatches tool calls, enforces confirmation (`ConfirmationGuard`), measures latency per hop.
- **retriever** (inside relay): **Vertex AI embeddings** + **Firestore vector search**. Embeds `query_original` and `query_en` in one batch, runs KNN for each, merges with RRF, keeps sources varied.
- **ops_mock** (`src/kural/ops_mock`): mock field-operations REST API on **Cloud Run** + Firestore: services, diagnostics, remote fixes, van stock, service requests.
- **adapters**: `ServiceRequestAdapter` / `StockAdapter` (`mock` | `sheets`, selected by `SR_BACKEND` / `STOCK_BACKEND`) and `NetworkOpsAdapter` (`mock` only, `NETOPS_BACKEND`).
- **ingest** (`src/kural/ingest`): Cloud Run Job. Chunk, tag language, `summary_en` from Gemini Flash, embed, upsert to `kb_chunks`.
- **eval** (`src/kural/eval`): Recall@5 on text, voice-scenario replay, Gemini Pro judge, writes `docs/eval-report.md`.
- Shared state (pending actions, metrics, sessions) lives in **Firestore**, never only in memory (Cloud Run affinity is best-effort).
- **Only one LLM sits in the runtime hot path: the Live model.** There are no extra synthesis or translation LLM calls at runtime.

Full detail: `docs/architecture.md`, `docs/prompt-flow.md`, `docs/api.md`, `contracts/`.

## 3. Tech stack
| Area | Choice |
|---|---|
| Python | 3.12, **uv** for deps, FastAPI, uvicorn, pydantic v2, pydantic-settings, httpx, `google-genai` (Live + embeddings, `vertexai=True`), `google-cloud-firestore` (AsyncClient), `firebase-admin`, `google-api-python-client` + `google-auth` (Sheets, Phase 2) |
| Tests | pytest, pytest-asyncio, Firestore emulator, `FakeLiveSession` for unit tests |
| Lint | ruff (lint + format) |
| Web | TypeScript (strict), Vite, Firebase JS SDK, no UI framework |
| Infra | Cloud Run (services + job), Firestore (Native), Firebase Hosting + Auth, Artifact Registry, Cloud Build, Google Sheets API |
| Audio tools | ffmpeg (noise mixing for spike and eval) |

Adding any dependency outside this list: **ask first**. Adding any AI tool or service outside the approved event list: **flag "check it's approved with the organisers"** and name an alternative.

## 4. Repo structure
```
CLAUDE.md                 this file
README.md                 judge-facing quickstart (finished on Day 6)
.env.example              every backend env var (web vars: web/.env.example)
contracts/                SOURCE OF TRUTH for interfaces (tools.json, ws-protocol, mock OpenAPI, data models)
prompts/                  versioned runtime/offline prompts (name_vN.md), loaded from disk
docs/                     architecture, prompt-flow, prompt-log, tool-usage, decisions, evidence, api, reports
  screenshots/            evidence screenshots (named E<nn>-<what>.png)
handoff/                  task prompts (build order), deploy + verification prompts, mock-data spec
data/spec/                scenarios.yaml (human-designed)
data/corpus/              generated + human-reviewed knowledge docs (markdown + front matter)
data/seed/                services.json, line_state.json, van_stock.json, diag_rules.json for Firestore seed
data/eval/                gold queries, voice scenarios, audio
spike/                    Day-1 Live API spike (CLI, replay, report data)
src/kural/shared/         config, logging, models (pydantic), firestore client, prompt loader
src/kural/relay/          FastAPI WS app, live session, tools, guard, retriever, metrics, adapters
src/kural/ops_mock/       mock field-ops REST API (services, diagnostics, remote fixes, stock, SRs)
src/kural/ingest/         ingest job
src/kural/eval/           eval harness
web/                      browser client
tests/                    pytest suites mirroring src/
scripts/                  deploy.sh, mix_noise.sh, seed.py, etc.
```

## 5. Commands
```bash
# setup
uv sync
(cd web && npm ci)
cp .env.example .env    # fill in local values
cp web/.env.example web/.env

# run locally
gcloud emulators firestore start --host-port=localhost:8085 &   # export FIRESTORE_EMULATOR_HOST=localhost:8085 for tests
uv run uvicorn kural.ops_mock.main:app --port 8081
uv run uvicorn kural.relay.main:app --reload --port 8080
# If Windows Smart App Control blocks uvicorn.exe: uv run python -m uvicorn kural.relay.main:app --port 8080
(cd web && npm run dev)

# data
uv run python -m kural.ingest.generate --spec data/spec/scenarios.yaml --out data/corpus
uv run python -m kural.ingest.run --corpus data/corpus
uv run python scripts/seed.py

# test / lint
uv run pytest -q
uv run ruff check . && uv run ruff format --check .
(cd web && npm run lint && npm test)

# eval
uv run python -m kural.eval.recall --gold data/eval/gold_queries.jsonl
uv run python -m kural.eval.voice --scenarios data/eval/voice_scenarios.yaml --relay $RELAY_WS_URL

# spike
uv run python spike/live_cli.py --mode mic
uv run python spike/live_cli.py --mode replay --audio spike/audio --noise spike/audio/noise_street.wav

# deploy
./scripts/deploy.sh all      # or: relay | mock | ingest | web
```

**Dev machine is Windows (PowerShell).** Show PowerShell versions of commands when you tell me to run something.
Write new helper scripts in Python (cross-platform) rather than bash where practical.
Keep deploy.sh / mix_noise.sh as bash and also give a PowerShell wrapper or note
that they can be run from Git Bash or Cloud Shell.

## 6. Environment variables (names only; see .env.example)
`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION` (Live/embedding model region), `RUN_REGION`, `LIVE_MODEL_ID`, `LIVE_VOICE_NAME`, `VAD_SILENCE_MS`, `EMBEDDING_MODEL_ID`, `EMBEDDING_DIM`, `TEXT_MODEL_LOCATION`, `ENRICH_MODEL_ID`, `GENERATOR_MODEL_ID`, `JUDGE_MODEL_ID`, `FIRESTORE_DATABASE`, `FIRESTORE_EMULATOR_HOST`, `FIREBASE_PROJECT_ID`, `FIREBASE_AUTH_EMULATOR_HOST`, `ALLOWED_ORIGINS`, `SR_BACKEND`, `STOCK_BACKEND`, `NETOPS_BACKEND`, `OPS_MOCK_URL`, `OPS_MOCK_PUBLIC_URL`, `ADAPTER_TIMEOUT_S`, `ADAPTER_WRITE_TIMEOUT_S`, `IDEMPOTENCY_WAIT_S`, `TOOL_TIMEOUT_S`, `WRITE_TOOL_TIMEOUT_S`, `WRITE_RECHECK_S`, `WRITE_RECHECKS`, `SHEETS_SPREADSHEET_ID`, `SHEETS_SR_RANGE`, `SHEETS_STOCK_RANGE`, `PENDING_ACTION_TTL_S`, `MAX_WRITES_PER_SESSION`, `RETRIEVAL_TOP_K`, `RETRIEVAL_MIN_SCORE`, `RETRIEVAL_TIMEOUT_S`, `RELATED_INCIDENTS_MAX`, `RELATED_INCIDENTS_MAX_AGE_DAYS`, `STORE_TRANSCRIPTS`, `LOG_LEVEL`, `PROMPT_LIVE_SYSTEM`, `PRICE_AUDIO_IN_PER_M`, `PRICE_AUDIO_OUT_PER_M`, `PRICE_TEXT_IN_PER_M`, `PRICE_TEXT_OUT_PER_M`, `METRICS_FINALIZE_GRACE_S`, `METRICS_SPEECH_PEAK`, `ENABLE_FIELD_NOTES`. Web (in `web/.env`, see `web/.env.example`; never in Python Settings): `VITE_RELAY_WS_URL`, `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_APP_ID`, `VITE_FIREBASE_AUTH_EMULATOR_HOST` (dev only, optional).

**Region note:** the Live model is only served in certain regions (2.5 Native Audio GA: us-* / europe-*; check what the chosen model supports). Put the relay and Firestore **in the same region as the Live model**. The Day-1 spike measures the latency.

## 7. Coding conventions
- **Contracts first.** `contracts/` + `src/kural/shared/models.py` are the single source of truth. If you change an interface, update the contract, the models, `docs/api.md` and the tests **in the same commit**.
- Type hints everywhere. Pydantic v2 models at every boundary (WS messages, tool args/results, REST bodies, Firestore docs).
- Config only via `kural.shared.config.Settings` (pydantic-settings). Never read `os.environ` anywhere else.
- **Model IDs, regions, URLs and thresholds come from config.** Never hard-code them.
- Async I/O in the relay. No blocking calls in the event loop (use Firestore `AsyncClient` and `httpx.AsyncClient`).
- Prompts live in `/prompts/<name>_vN.md` and load through `kural.shared.prompts.load(name, version)`. No prompt text inline in Python.
- Structured JSON logs via `kural.shared.logging.get_logger`. Always include `session_id`, `turn`, and `hop` where relevant. Never log raw audio, tokens or secrets.
- Unit tests never call the real Gemini API. Use `FakeLiveSession` and fake embeddings. Real API calls happen only in `spike/`, `eval/` and tests marked `@pytest.mark.live` (skipped by default).
- Small, focused modules. Functions under ~50 lines where practical. Docstrings on public functions.
- Conventional commits (`feat(relay): …`, `test(guard): …`, `docs: …`). Each task ends with a commit.

## 8. Safety rules (non-negotiable)
1. **Writes only go through `propose_* → confirm_action → ConfirmationGuard → adapter`.** Never add any other code path that calls an adapter's write methods (`ServiceRequestAdapter.create`, `NetworkOpsAdapter.execute`).
2. The guard is **deterministic** (no LLM decides). Its rules are in `contracts/data-models.md §Guard`.
3. Verify the Firebase ID token **before** opening a Live session.
4. Secrets: there are none by design (Sheets and Vertex AI use service-account auth / ADC). If one is ever needed, use Secret Manager in the cloud and `.env` locally (gitignored). Never commit, print or log them.
5. Don't store raw audio. Persist transcripts only when `STORE_TRANSCRIPTS=true`.
6. Never call Vertex AI from the browser.

## 9. Do / Don't
**Do:** measure every hop; keep turns short for latency; write the test first for guard and retriever logic; update `.env.example` when adding config; keep `docs/api.md` in sync with the WS protocol.
**Don't:** add a second LLM call to the runtime path; add frameworks (React, LangChain, ADK) without asking; silently change `contracts/`; leave TODOs on the critical path; use real company names (including real telecom operators or device brands), logos, real people's data or real customer data in the corpus or seed data.

## 10. Prompt and decision log rule (required for submission evidence)
At the **end of every task**, append to `docs/prompt-log.md`:
```
### <YYYY-MM-DD HH:MM IST> · <Task ID> · <short title>
- Prompt given (excerpt, max 10 lines):
- What I (Claude Code) did:
- Key decisions + why:
- Changed vs previous version (if a prompt in /prompts changed: old → new, diff summary):
- Measured effect (tests, latency, recall, eval score), or "n/a":
- Human review needed on:
```
- Any design decision → also add a row to `docs/decisions.md` (Decision | Reason | Alternatives | Decided by | Date).
- When a runtime prompt changes, **create a new file** (`live_system_v2.md`) instead of editing the old one, and log the reason and the eval effect.
- Note screenshot opportunities in `docs/evidence-log.md` (status "To capture").

## 11. Definition of done (every task)
- [ ] Acceptance criteria in the task prompt are met
- [ ] Tests written and passing (`uv run pytest -q`); ruff clean
- [ ] Contracts, models and docs updated if interfaces changed
- [ ] `.env.example` updated if config changed
- [ ] `docs/prompt-log.md` entry added; decisions logged
- [ ] Committed with a conventional commit message
