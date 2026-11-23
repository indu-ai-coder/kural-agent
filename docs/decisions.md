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
