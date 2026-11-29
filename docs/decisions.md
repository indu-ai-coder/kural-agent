# Decisions Log

| # | Decision | Reason | Alternatives rejected | Decided by | Stage / Date |
|---|---|---|---|---|---|
| 1 | Native audio (Live API) is the main path; no cascade unless the gate fails | "Native audio-to-audio" in the brief | STT→LLM→TTS cascade | GenAI proposed, Human confirmed | S1 · 22 Nov |
| 2 | Companion screen is required | Citations, understanding and latency must be visible | Voice-only | GenAI | S1 · 22 Nov |
| 3 | Confirmation enforced on the server | Trust and safety Must | Prompt-only | GenAI | S1 · 22 Nov |
| 4 | Recorded continuous-take demo with measured latency overlay | Judging = video; credibility | Live demo | Human | S2 · 22 Nov |
| 5 | Mock API first, real backend behind the same adapter | Reduce risk, still reach "real" | Real-first / mock-only | Human (adapter: GenAI) | S2 · 22 Nov |
| 6 | Repo and docs treated as judged deliverables | Judging criteria | — | Human | S2 · 22 Nov |
| 7 | Languages: Tamil + Tanglish + English | Team fluency | Hinglish | Human | S2 · 22 Nov |
| 8 | Use case: plant maintenance technician, CHN-1 (fictional) | Shows noise, cross-language, two actions | Retail, telecom field | Human (default accepted) | S2 · 22 Nov |
| 9 | Option B: Cloud Run relay holds the Vertex Live session | 31/35: security, guard, measurement | A browser-direct (24), C ADK (26) | GenAI recommended, Human approved | S3 · 22 Nov |
| 10 | Firestore vector search + Vertex multilingual embeddings | Latency, simplicity | Vertex AI Search, RAG Engine (fallback) | GenAI | S3 · 22 Nov |
| 11 | Tool args `query_original` + `query_en` | Cross-language recall at no extra cost | Separate translation call | GenAI | S3 · 22 Nov |
| 12 | Two-step propose/confirm + deterministic guard | No action without confirmation | LLM-judged confirmation | GenAI | S3/S4 · 22 Nov |
| 13 | Model ID in config; Day-1 spike compares 2.5 Native Audio GA vs newest Live model | 2.5 GA retires 13 Dec 2026 | Hard-coding | GenAI, Human at gate | S4 · 22 Nov |
| 14 | One LLM in the runtime path | Latency | Extra synthesis / translation LLM | GenAI | S4 · 22 Nov |
| 15 | All shared state in Firestore | Cloud Run affinity is best-effort | In-memory | GenAI | S4 · 22 Nov |
| 16 | Latency = client VAD end → first audio played | Honest, visible | Server-only timing | GenAI | S4 · 22 Nov |
| 17 | Gate Mon 18:00; Phase 2 checkpoint Thu 18:00; freeze Fri 21:00 | Contain risk | — | GenAI, Human approved | S5 · 22 Nov |
| 18 | English subtitles on Tamil speech in the video | Judges may not speak Tamil | — | GenAI | S5 · 22 Nov |
| 19 | Real backend = Google Sheets for work orders **and** inventory; Jira dropped | No approval risk (SE-3), stronger Google-tool story (SE-1), visible in the demo, no secrets | Jira Cloud, ServiceNow PDI | GenAI recommended, Human approved | S6 · 22 Nov |
| 20 | Resolved 18 orientation findings from Claude Code (env split, resume/go_away + lang in WS protocol, Tamil-safe tokenisation, neutral phrases, Python-side retrieval filtering, UI-confirm same turn allowed, refused never stored, uid_hash for actors, stretch tool gated) | Package inconsistencies would break T00/T06/T08/T12/T21 | Leaving them to be found during build | GenAI found (Claude Code), GenAI proposed fixes (Claude coach), Human approved | T00-pre · 23 Nov |
| 21 | Use case changed from plant maintenance (CHN-1) to telecom field engineers of a fictional broadband + DTH operator in Tamil Nadu, with three flows: Know (docs/wiki), Raise (service request), Fix (diagnose + remote fix via a network API, then verify) | Team's telecom domain expertise; Telecom and Field Services are named sectors; repeat-visit and first-time-fix KPIs give a clearer ROI; SR creation maps directly to the ticketing action in the brief | Keep plant maintenance (#8) | Human decided, GenAI (Claude Code) proposed flows and tools | Stage 1 deck · 28 Nov |
| 22 | Telecom contracts: 8 tools (5 reads, propose_service_request + propose_remote_fix, confirm_action); ops-mock replaces plant-mock; guard runs diagnostics right after a remote fix and returns post_check; Sheets holds service requests + van stock (read-only); customers identified only by service ID; env vars renamed (SR_BACKEND, STOCK_BACKEND, NETOPS_BACKEND, OPS_MOCK_*) | Implements decision 21 with safety kept in code (verification is deterministic, not model-judged) and privacy by design | Model-run verification; part reservation; real network API (none available) | GenAI (Claude Code) proposed, Human approved ("Yes, update repo") | Stage 1 · 28 Nov |
| 23 | Pydantic models use two bases: Strict (extra fields rejected) for REST bodies and WS client messages; Lenient (extra ignored) for LLM tool args and stored docs | Contracts stay exact where we control both sides, while a stray field from the model never breaks a turn | One strict base everywhere; no validation of LLM args | GenAI (Claude Code) | T00 · 28 Nov |
| 24 | Spike audio I/O uses `sounddevice` (optional uv group `spike`, raw int16 streams, no numpy); TTFA is measured from the local RMS-VAD's last voiced frame to the first Live audio chunk | Prebuilt Windows wheels with bundled PortAudio (pyaudio often needs a build); raw streams keep the spike dependency-light; measuring from the last voiced frame keeps hangover time out of TTFA, while the server's VAD silence wait stays in because users feel it | pyaudio; numpy-based streams; measuring from server `turn_complete` | GenAI (Claude Code), allowed by T01 | T01 · 29 Nov |
