# Tool Usage Statement

> Template. Finalised on Day 6 (DOC-1) and in Stage 7. Each tool must do **real work** (SE-8).

| Tool | Where it's used | Why selected | What it did | Alternatives considered | Approved? |
|---|---|---|---|---|---|
| Gemini Live API (native audio) on Vertex AI | relay: voice dialogue, intent, tool calls, synthesis | Native barge-in, VAD, transcripts, multilingual; the brief requires it | | Cascaded STT/LLM/TTS | ✅ event list |
| Vertex AI embeddings | retriever + ingest | Multilingual, same platform | | Vertex AI Search, RAG Engine | ✅ |
| Gemini Flash / Pro (Vertex AI) | corpus generation, chunk enrichment, eval judge | Fast, cheap offline work; strong judge | | Manual authoring | ✅ |
| Cloud Run | relay, ops-mock (field-ops mock API), ingest job | WebSockets, autoscaling, service accounts | | GKE, Compute Engine | ✅ |
| Firestore | vector index, pending actions, metrics, mock DB | One database: vectors + documents | | AlloyDB, Vertex Vector Search | ✅ (Firebase) |
| Firebase Hosting + Auth | web client, sign-in | Static CDN, simple auth | | Cloud Storage + IAP | ✅ |
| Claude Code | primary coding agent for every module | Approved for the event; strong at multi-file work | | Gemini Code Assist | ✅ confirmed |
| Claude (chat, project coach) | Stages 1–7 design and planning | Structured architecture coaching | | — | ✅ |
| Google Antigravity | *only if used for real work* | | | | ✅ event list |
| Google Sheets API | Phase 2 real backend: service requests + van stock | Google-native, visible live update in the demo, service-account auth (no secrets), no extra approval needed | | Jira Cloud / ServiceNow (rejected: approval risk, extra work), Firestore mock only | ✅ Google Workspace API |
| ffmpeg | noise mixing for spike and eval | Standard audio tool | | sox | n/a (not AI) |
