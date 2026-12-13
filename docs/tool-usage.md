# Tool Usage Statement

> Every tool below did real work in this repo (SE-8). "Where" points to the code, config or command; "What it did" is taken from the code, the deploy and the logs in [prompt-log.md](prompt-log.md). Google Antigravity was on the approved list but was **not used**, so it is not listed.

## Google AI and Google Cloud

| Tool | Where it's used | Why selected | What it did | Alternatives considered | Approved? |
|---|---|---|---|---|---|
| **Gemini Live API, native audio** (`gemini-3.8-live`, Vertex AI, us-central1) | `src/kural/relay/live_session.py` (one session per client), `prompts/live_system_v7.md`, `contracts/tools.json` | Native barge-in, VAD and transcripts in one stream; multilingual; the brief requires it. Chosen over `gemini-live-2.5-flash-native-audio` at the Day-1 gate (decision 28) | The whole runtime conversation: hears Tamil / Tanglish / English, picks Know / Raise / Fix, calls the 8 tools (incl. writing `query_en` for cross-language search), speaks the answer and the word-for-word read-back, stops on interruption. Spike: TTFA p50 1.28 s quiet / 1.26 s street, barge-in p50 481 ms, 10/10 understood in street noise | Cascaded STT → LLM → TTS (higher latency, no native barge-in); 2.5 Flash native audio (slower, 4 invented facts in the spike) | ✅ event list |
| **Vertex AI embeddings** (`gemini-embedding-001`, 768-d) | `src/kural/relay/retriever.py`, `src/kural/ingest/` | Multilingual, same platform and auth as Live | Embedded 43 docs → 100 chunks at ingest; at runtime embeds `query_original` + `query_en` in one batch. Doc Recall@5 0.98, English → Tamil chat 1.00 | Vertex AI Search, RAG Engine (less control over the dual-query merge) | ✅ |
| **Gemini Flash** (`gemini-3.8-flash`) | `src/kural/ingest/enrich.py` (`prompts/chunk_enricher_v2.md`) | Fast, cheap offline enrichment | Wrote `summary_en` and tags for every chunk, so Tamil chats are also findable by English queries | Manual summaries | ✅ |
| **Gemini Pro** (`gemini-3.1-pro-preview`) | `src/kural/ingest/corpus_gen.py` (`prompts/corpus_generator_v3.md`) | Strong long-form generation from the scenario spec | Generated the fictional corpus (SOPs, manuals, tickets, Tamil/Tanglish chats, wiki) from `data/spec/scenarios.yaml`; every doc then human-reviewed. Also the **eval judge** (`prompts/eval_judge_v2.md`) in the voice-scenario eval (`src/kural/eval/voice.py`): scored 103 turns on grounded, language match, correct facts, safety first, honest fix report, privacy. | Hand-writing 43 docs | ✅ |
| **Cloud Run** (services + job) | `kural-relay` (WebSocket, session affinity, 3600 s timeout), `ops-mock` (private), ingest job; `scripts/deploy.sh` | WebSockets, autoscaling, per-service service accounts, no servers to manage | Serves every live session; ops-mock answers diagnostics / remote fixes / stock in 0.03–0.11 s in-region (warm) | GKE, Compute Engine | ✅ |
| **Firestore** (Native, vector search) | `kb_chunks` vector index, `pending_actions` (TTL), `sessions`, `turns`, mock data | One database for vectors and documents | KNN retrieval; stores the guard's pending actions (so a confirm works across Cloud Run instances), per-turn metrics and transcripts | AlloyDB + pgvector, Vertex Vector Search | ✅ (Firebase) |
| **Firebase Hosting + Authentication** | `web/`, `firebase.json`, `src/kural/relay/auth.py` | Static CDN and Google sign-in with no backend to build | Hosts https://kural-agent-indu.web.app; the relay verifies the Firebase ID token before opening a Live session (close 4401 otherwise) | Cloud Storage + IAP | ✅ |
| **Cloud Build + Artifact Registry** | `cloudbuild.yaml`, repo `kural` | Builds in the project with its own least-privilege service account | Builds and stores the relay and ops-mock images tagged with the git commit | Local Docker builds | ✅ |
| **Google Sheets API** | `src/kural/relay/adapters/sheets_service_requests.py` (`SR_BACKEND=sheets`) | Google-native, visible live in the demo, service-account auth (no secrets) | The real system of record for service requests: confirmed SRs are appended as rows (`SR-20001` = row 2), with idempotency by `confirmation_id` | Jira / ServiceNow (approval risk, extra work); Firestore mock only | ✅ Google Workspace API |

## AI coding and design assistants

| Tool | Where it's used | Why selected | What it did | Alternatives considered | Approved? |
|---|---|---|---|---|---|
| **Claude Code** | The whole repo; every task is logged in [prompt-log.md](prompt-log.md) | Approved for the event; strong at multi-file work with tests | Wrote the code, tests (535 Python + 58 web), runtime prompts v1–v7, contracts, deploy scripts and docs from the task prompts; ran the spike, the Recall@5 eval and the voice-scenario eval on real recorded voices; read Cloud Run logs to find bugs (e.g. repeated speech, decision 68) | Gemini Code Assist | ✅ confirmed |
| **Claude (chat, project coach)** | Stages 1–7 design and planning | Structured architecture coaching | Requirements breakdown, option scoring, architecture and prompt-flow diagrams, the build plan and the `handoff/` task prompts | — | ✅ |
| **ChatGPT** | Offline only: `data/eval/gold_queries.jsonl` review | A second opinion on the eval gold set | Suggested corrections to the 20 gold queries; Claude Code applied and adjusted them, the human approved. Not used in the product | — | used offline on eval data only |

## Other tools (not AI)

| Tool | Where | What it did |
|---|---|---|
| ffmpeg | `scripts/mix_noise.sh` / `.ps1` | Mixed street noise (CC BY-SA 4.0 recording) into test clips at ~10 dB SNR for the spike |
| uv, ruff, pytest, Vite, ESLint, Vitest | build and test | Dependencies, lint, tests, web build |

## Who did what
- **Human (Indumathi):** chose the problem and the users; designed the field scenarios; reviewed the generated corpus, the chats' speaker roster and the gold queries; made the Live-model gate decision; approved every design decision ([decisions.md](decisions.md), "Decided by"); ran the deploys and tested by voice; recorded the demo.
- **GenAI:** Claude Code built and measured; Gemini runs the product and generated the fictional knowledge base; ChatGPT only reviewed eval data.
