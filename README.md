# Kural (குரல்): a voice agent for telecom field engineers

![Kural: Speak, Decide, then Know, Raise or Fix](docs/assets/logo/kural-logo.png)

> A real-time, voice-to-voice **AI Knowledge & Decision Agent** for telecom field service, built on the **Gemini Live API (native audio) on Vertex AI**, **Cloud Run**, **Firestore vector search** and **Firebase**. Engineers fixing broadband, Wi-Fi and DTH faults ask in **Tamil, Tanglish or English**. Kural answers from company knowledge across languages with the sources on screen (**Know**), raises service requests (**Raise**) and runs remote fixes that are re-checked afterwards (**Fix**). It acts only after a spoken read-back and a clear "yes".

| | |
|---|---|
| **Live app** | https://kural-agent-indu.web.app (sign in with any Google account; all data is fictional) |
| **Demo video** | [Watch the 2.5-minute demo](https://drive.google.com/file/d/1yctKYaMtnG-wJubdDkRolmv5CVF8J9q_/view?usp=sharing) (Google Drive) |
| **LinkedIn post** | [Read the post](https://lnkd.in/p/ge4J7bFm) |
| **Event** | PromptWars / Build with AI, Challenge 1 (AI Knowledge & Decision Agent) |

"Thendral Connect" is a **fictional** operator. There are no real customers, operators, brands or people anywhere in the corpus, seed data or logs. Customers are identified only by service ID (for example `SVC-88107`).

---

## Headline results (measured)

Every number below comes from [docs/eval-report.md](docs/eval-report.md), [docs/spike-report.md](docs/spike-report.md) or [docs/prompt-log.md](docs/prompt-log.md). What hasn't been measured is listed as such.

| What | Result | Source |
|---|---|---|
| Retrieval Doc Recall@5 / Chunk Recall@5 | **0.98 / 0.86** (18 answerable gold queries, human-reviewed) | eval-report, T07 re-run |
| Cross-language retrieval, English query → Tamil chat | **1.00** of gold chunks in the top 5 | eval-report |
| Cross-language retrieval, Tamil/Tanglish query → English SOP | 0.72 (chunk) | eval-report |
| Time to first audio (TTFA), answers without tools, p50 | **1.28 s / 1.26 s** quiet / street noise (Day-1 test, 10 clips each); **1.65 s on Cloud Run** (74 real turns, 900 ms end-of-speech wait) | spike-report T02; eval-report (Cloud Run sessions) |
| Understood in ~10 dB street noise | 10/10 clips (vs 8/10 for the 2.5 Flash native-audio model) | spike-report |
| Barge-in: model stops, p50 / browser playback flushed | **481 ms** (5/5) / **0.2 ms** after the `interrupted` event | spike-report T03, prompt-log T14 |
| Answers that need tool calls (diagnostics + knowledge search), Cloud Run | **3.0 s p50 / 6.6 s p95** (92 real turns); the tools themselves take 0.13–0.25 s p50 each | eval-report (Cloud Run sessions) |
| Sessions on Cloud Run (4–6 Dec) | 33 of 48 ended resolved (16) or with an SR raised (17); the rest were tests and partial takes | eval-report (Cloud Run sessions) |
| Writes without a confirmed read-back | Prevented in code by `ConfirmationGuard` (deterministic, unit-tested); no LLM decides | [contracts/data-models.md](contracts/data-models.md) |
| Model cost per turn, Cloud Run | **1.24 US cents p50** (≈ ₹1.1; 211 real turns); design estimate ₹3.0–4.3 per resolved query | eval-report, [docs/roi.md](docs/roi.md) |
| Automated tests | 535 Python tests passed (51 skipped: live/emulator), 58 web tests passed; ruff + ESLint clean | `uv run pytest -q`, `npm test` |

Not yet measured: voice-scenario task completion, LLM-judge groundedness and language-match rates. The 20 × 2 voice scenarios and a judge prompt exist, but the end-to-end voice eval and the judge harness were not built in time.

---

## The problem

### Target user and setting
Field engineers of a broadband and DTH operator in Tamil Nadu (Chennai South zone). They fix fibre broadband (FTTH), home Wi-Fi and DTH TV faults at customers' homes, at street cabinets and on poles. Their **hands are busy** (ladder, splicing kit, dish alignment), the setting is **noisy** (traffic, rain, generators), and they speak **Tamil, Tanglish or English**, often in one sentence. Details: [docs/architecture.md §1](docs/architecture.md#1-target-user-and-setting).

### Operational friction
The knowledge an engineer needs is spread across English SOPs and device manuals, English trouble tickets, **Tamil/Tanglish NOC and field-team chats**, and a mixed-language wiki. On a typical fault the engineer searches the KMS on a phone in English, calls the NOC or a senior colleague, waits on hold for a remote check, then fills an SR form in another app. That costs an estimated 10–15 minutes per visit, and faults that could have been fixed remotely or diagnosed correctly turn into **repeat visits**. Details: [docs/architecture.md §2](docs/architecture.md#2-operational-friction).

---

## What it does (30-second version)

| Use case | The engineer says (Tanglish) | Kural does |
|---|---|---|
| **Know** | "SVC-88107, ONT la LOS red light, customer offline. Enna pannanum?" | Searches SOPs, manuals, tickets, NOC chats and the wiki **in the spoken language and in English at once**, merges the results, answers in the engineer's language with safety first, and shows the sources (a Tamil NOC chat card is marked TA). |
| **Raise** | "C-14 cabinet la splitter fault. Fibre team-ku P1 SR podu." | Checks for an open SR, checks van stock if parts are needed, reads the SR back word for word, and on "sari, confirm" creates it in **Google Sheets** and says the SR ID. |
| **Fix** | "Wi-Fi slow nu solraanga. Remote-a check panni fix pannu." | Runs read-only diagnostics, proposes a remote fix, reads it back, executes it after the "yes", **re-checks the line** and says before → after. If the fix didn't work, it proposes an SR. |

| Know: fibre (SVC-88107) | Know: DTH in Tamil (SVC-88124) |
|---|---|
| ![Know, fibre](docs/screenshots/E54-know-fibre-svc88107.png) | ![Know, DTH](docs/screenshots/E55-know-dth-svc88124.png) |
| **Raise: P1 SR, spoken yes, SR-20001** | **Fix: remote fix verified by the post-check** |
| ![Raise](docs/screenshots/E56-raise-sr-20001.png) | ![Fix](docs/screenshots/E57-fix-verified-svc88112.png) |

The SR lands as a row in Google Sheets, the real system of record:

![SR-20001 in Google Sheets](docs/screenshots/E52-sheet-sr-row.png)

Engineers can interrupt Kural mid-sentence (barge-in), type instead of speaking, and see the transcript, sources, action card and per-turn latency on screen.

---

## Architecture

![Kural architecture with numbered runtime steps](docs/assets/architecture.png)

| Piece | Runs on | Role |
|---|---|---|
| `web/` | Firebase Hosting + Firebase Auth | TypeScript, no UI framework. AudioWorklet mic (16 kHz PCM16), 24 kHz playback with instant flush on barge-in, panels for transcript, sources, action card and latency. |
| `src/kural/relay` | Cloud Run (WebSocket) | One **Gemini Live** session per client; verifies the Firebase ID token *before* opening it; dispatches tool calls; `ConfirmationGuard`; per-hop latency and cost metrics. |
| Retriever (in the relay) | Vertex AI embeddings + Firestore vector search | Embeds `query_original` and `query_en` in one batch, runs a KNN search for each, merges with RRF, boosts the service's cabinet, keeps the sources varied. |
| `src/kural/ops_mock` | Cloud Run (private) + Firestore | Mock field-operations API: services, diagnostics, remote fixes, van stock, SRs. |
| Adapters | in the relay | `ServiceRequestAdapter` (`mock` or **`sheets`**), `StockAdapter`, `NetworkOpsAdapter` (mock only: there is no real network). |
| `src/kural/ingest` | offline (Python run) | Chunk, tag language, `summary_en` from Gemini Flash, embed, upsert to `kb_chunks` (43 docs → 100 chunks). |
| `src/kural/eval` | offline | Recall@5 on the gold queries; a WebSocket client for scenario replay. |

**Only one LLM sits in the runtime hot path: the Live model.** There are no extra synthesis or translation calls at runtime; cross-language retrieval works because the model passes an English version of the query (`query_en`) to `search_knowledge`.

Full detail: [docs/architecture.md](docs/architecture.md) · [docs/prompt-flow.md](docs/prompt-flow.md) · [docs/api.md](docs/api.md) · [contracts/](contracts/)

### Action execution path
Writes only ever go through **`propose_*` → spoken read-back → `confirm_action` → `ConfirmationGuard` → adapter**. There is no other code path to an adapter's write methods.

- **Raise:** `get_open_requests` (duplicate check) / `check_van_stock` → `propose_service_request` stores a pending action in Firestore and returns `readback_text` → the model reads it back word for word → the engineer says "sari, confirm" (or taps Confirm) → `confirm_action` → the guard checks it deterministically (the action is pending, not expired and from the same session; the reply has a yes and no negation, in Tamil, Tanglish or English; a per-session write limit applies at propose time) → `ServiceRequestAdapter.create(idempotency_key=confirmation_id)` → SR ID spoken and shown.
- **Fix:** `get_service` → `run_diagnostics` (read-only) + `search_knowledge` → `propose_remote_fix` → read-back → confirmation → guard → `NetworkOpsAdapter.execute` → the relay **re-runs diagnostics** and stores `post_check` → the model says whether it worked; if not, it moves on to Raise.

Diagrams of both paths: [docs/architecture.md §5](docs/architecture.md#5-action-execution-path). Guard rules: [contracts/data-models.md](contracts/data-models.md).

---

## Quickstart (local)

Prerequisites: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 20+, the gcloud CLI (Firestore emulator and Application Default Credentials), and a Google Cloud project with Vertex AI and Firebase Auth (Google sign-in) enabled. The dev machine for this project is Windows, so commands are PowerShell.

```powershell
uv sync
Set-Location web; npm ci; Set-Location ..
Copy-Item .env.example .env            # set GOOGLE_CLOUD_PROJECT etc.; no secrets needed
Copy-Item web/.env.example web/.env    # Firebase web config of your project; sign in with Google on localhost
gcloud auth application-default login
```

Run each in its own terminal:

```powershell
gcloud emulators firestore start --host-port=localhost:8085
$env:FIRESTORE_EMULATOR_HOST="localhost:8085"; uv run python scripts/seed.py
$env:FIRESTORE_EMULATOR_HOST="localhost:8085"; uv run python -m uvicorn kural.ops_mock.main:app --port 8081
$env:FIRESTORE_EMULATOR_HOST="localhost:8085"; uv run python -m uvicorn kural.relay.main:app --port 8080
Set-Location web; npm run dev
```

Load the knowledge base (uses Vertex AI embeddings; the corpus is already in `data/corpus/`):

```powershell
uv run python -m kural.ingest.run --corpus data/corpus
```

Tests and lint:

```powershell
uv run pytest -q
uv run ruff check .; uv run ruff format --check .
Set-Location web; npm run lint; npm test
```

Unit tests never call the real Gemini API (`FakeLiveSession`, fake embeddings); tests marked `live` are skipped by default.

## Deploy (Cloud Run + Firebase)

One project, one region (`us-central1`, where `gemini-3.8-live` is served). Three least-privilege service accounts, images built by Cloud Build into Artifact Registry, **no secrets**: Vertex AI, Firestore, Sheets and the relay → ops-mock calls all use service-account identity.

```powershell
.\scripts\deploy.ps1 all     # or: iam | mock | relay | web | ttl | urls  (wraps scripts/deploy.sh; Git Bash or Cloud Shell also work)
```

Roles, settings, checks and rollback: [docs/deploy.md](docs/deploy.md).

---

## Commercial viability

Running cost is a few rupees per resolved query against hundreds of rupees for a repeat visit:

- **Unit cost:** ≈ ₹3.0–4.3 per resolved query (design estimate; measured model cost is 0.2 → 1.1 US cents per turn).
- **At 1,000 engineers** (≈ 156k visits/month): ≈ ₹7–10 lakh/month model + cloud cost, against ≈ ₹47 lakh/month of avoided repeat visits (a 5-point first-time-fix gain) plus ≈ ₹78 lakh/month of engineer time saved.
- **Pricing:** illustrative ₹2,500 per engineer per month, 60–72% gross margin; a 3-month pilot with 50 engineers in one zone first.

All figures are assumptions to validate with an operator. Full model: [docs/roi.md](docs/roi.md).

---

## Tools used, and the GenAI vs human split

| Tool | Used for |
|---|---|
| Gemini Live API, native audio (`gemini-3.8-live`, Vertex AI) | The runtime voice agent: speech in and out, intent, tool calls, barge-in |
| Vertex AI embeddings (`gemini-embedding-001`) | Knowledge-base vectors and queries |
| Gemini Flash / Pro (Vertex AI) | Offline only: corpus generation (Pro), chunk summaries `summary_en` (Flash) |
| Cloud Run, Cloud Build, Artifact Registry | Relay, ops-mock, ingest job; builds and images |
| Firestore (Native, vector search) | Knowledge vectors, pending actions, sessions, metrics, mock data |
| Firebase Hosting + Auth | Web app and Google sign-in |
| Google Sheets API | Real backend for service requests (`SR_BACKEND=sheets`) |
| Claude Code | Coding agent for every module, tests, docs and deploy scripts ([docs/prompt-log.md](docs/prompt-log.md)) |
| Claude (chat) | Design coaching: requirements, options, architecture, plan |
| ChatGPT | Offline only: suggestions on the eval gold queries, applied by Claude Code and approved by the human |

**The human** chose the problem and the users, designed the field scenarios, reviewed the generated corpus and the gold queries, made the gate decision on the Live model, approved every design decision, ran the deploys and tested by voice. **Claude Code** wrote the code, tests, prompts and docs from task prompts, measured and reported results, and logged every task. Each decision records who made it: [docs/decisions.md](docs/decisions.md). Tool statement: [docs/tool-usage.md](docs/tool-usage.md).

Runtime prompts are versioned files (`prompts/live_system_v1.md` … `v9.md`; v9 is live), never edited in place; each change and its effect is in [docs/prompt-log.md](docs/prompt-log.md).

---

## Repo map

```
README.md            this file
contracts/           source of truth for interfaces: tools.json, WS protocol, mock OpenAPI, data models + guard rules
prompts/             versioned runtime and offline prompts (name_vN.md)
src/kural/shared/    config (pydantic-settings), logging, models, Firestore client, prompt loader
src/kural/relay/     FastAPI WS app, Live session, tools, ConfirmationGuard, retriever, metrics, adapters
src/kural/ops_mock/  mock field-ops REST API (services, diagnostics, remote fixes, stock, SRs)
src/kural/ingest/    corpus generation and ingest job
src/kural/eval/      Recall@5, WS replay client
web/                 browser client (TypeScript, Vite, Firebase)
data/                scenario spec, generated + reviewed corpus, seed data, eval sets
tests/               pytest suites mirroring src/
scripts/             deploy, seed, Sheets setup, WS test client, diagrams
spike/               Day-1 Live API spike (CLI and replay)
docs/                architecture, prompt flow, API, decisions, prompt log, eval report, ROI, deploy, evidence
handoff/             the task prompts the build followed
```

## Safety and privacy, by design
- Firebase ID token verified **before** a Live session opens; browser origin checked.
- Writes only after a deterministic guard; idempotency keys stop duplicate SRs or fixes.
- No raw audio stored; transcripts only when `STORE_TRANSCRIPTS=true`.
- No customer names, phone numbers or addresses exist anywhere; services are referenced by ID only.
- Vertex AI is never called from the browser; Firestore rules deny all browser access.

## Known limitations
- Remote fixes run against a mock network API; only service requests reach a real system (Google Sheets).
- Answers that need tools take about 3 s (p50) and up to 6.6 s (p95) on Cloud Run; spoken read-backs dropped a detail in 11 of 34 cloud checks (the screen card is always exact).
- The Sheets backend serialises SR creation per relay instance; two relay instances writing at the same moment are handled by relabelling, not by a lock.
- The voice-scenario evaluation (task completion, judge scores) was not built in time; Recall@5 and the spike are the measured evidence.
