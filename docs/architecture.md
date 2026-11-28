# Architecture

> Status: design baseline (Stage 4, re-scoped to telecom field service by decisions 21–22). DOC-1 on Day 6 updates it with as-built details and measured numbers.

## 1. Target user and setting
Field engineers of "Thendral Connect", a **fictional** broadband and DTH operator in Tamil Nadu (Chennai South zone). They fix fibre broadband (FTTH), home Wi-Fi and DTH TV faults at customers' homes, at street cabinets and on poles, and they move between jobs in vans. Their hands are busy (ladder, splicing kit, dish alignment), the setting is noisy (traffic, rain, generators), and they speak Tamil, Tanglish or English. The knowledge they need is spread across English SOPs and device manuals, English trouble tickets, Tamil/Tanglish NOC and field-team chats, and a mixed-language KMS wiki.

## 2. Operational friction
On a typical fault the engineer searches the KMS on a phone in English, calls the NOC or a senior colleague, waits on hold for a remote check, then fills an SR form in another app. Estimated time lost is 10–15 minutes per job, and faults that could have been fixed remotely or diagnosed correctly often turn into **repeat visits**. Day 6 replaces these estimates with measured or sourced figures.

## 3. Three use cases
| Use case | Example (Tanglish) | Tools | Outcome |
|---|---|---|---|
| **Know** | "DTH la E-48 no signal varudhu, mazhai illa. Enna check pannanum?" | `search_knowledge` | Grounded steps with sources on screen |
| **Raise** | "C-14 cabinet la splitter fault. Fibre team-ku P1 SR podu." | `get_open_requests`, `check_van_stock`, `propose_service_request`, `confirm_action` | SR in the ticketing sheet |
| **Fix** | "Wi-Fi slow nu solraanga. Remote-a check panni fix pannu." | `get_service`, `run_diagnostics`, `search_knowledge`, `propose_remote_fix`, `confirm_action` | Fix applied and verified by the relay's post-check; SR proposed if it failed |

## 4. High-level diagram
```mermaid
flowchart LR
  subgraph CLIENT["Field engineer phone - web app on Firebase Hosting"]
    MIC["Mic AudioWorklet<br/>16 kHz PCM, noiseSuppression, echoCancellation"]
    SPK["Playback 24 kHz<br/>flush on interrupt"]
    UI["Panels: transcript, citations,<br/>action card, latency per turn"]
    TXT["Typed fallback input"]
  end
  AUTH["Firebase Auth<br/>ID token"]
  subgraph RELAY["Cloud Run: voice-relay - FastAPI + google-genai SDK"]
    SM["Session manager<br/>resumption, compression"]
    TD["Tool dispatcher"]
    CG["Confirmation guard<br/>deterministic + post-check"]
    KR["Knowledge retriever<br/>dual query + RRF"]
    MET["Metrics and latency tracker"]
  end
  LIVE["Gemini Live native audio<br/>Vertex AI"]
  EMB["Vertex AI embeddings"]
  FS[("Firestore<br/>kb_chunks with vector index<br/>pending_actions, turns, sessions")]
  subgraph ACTIONS["Adapters - same interfaces for mock and real"]
    MOCK["Cloud Run: ops-mock<br/>services, diagnostics, remote fixes,<br/>van stock, SRs"]
    SHEETS["Google Sheets API<br/>service requests + van stock"]
  end
  ING["Cloud Run Job: ingest"]

  MIC -->|WSS PCM| SM
  TXT -->|WSS text| SM
  SM -->|audio + events| SPK
  SM -->|events| UI
  CLIENT -. sign-in .-> AUTH
  SM -. verify ID token .-> AUTH
  SM <-->|bidi WSS| LIVE
  LIVE -->|tool calls| TD
  TD --> KR --> EMB
  KR --> FS
  TD -->|reads: service, diagnostics, stock, open SRs| MOCK
  TD --> CG --> FS
  CG -->|SR create, remote fix| MOCK
  CG -. phase 2 SRs .-> SHEETS
  MET --> FS
  ING --> EMB
  ING --> FS
```

## 5. Action execution path
- **Raise:** spoken intent → Live model picks tools → `search_knowledge` (grounding), `get_open_requests` (duplicates) and/or `check_van_stock` → `propose_service_request` writes a `pending_actions` doc and returns `readback_text` → model reads it back → engineer says "sari, confirm" (or taps Confirm) → `confirm_action` → **ConfirmationGuard** (deterministic checks) → `ServiceRequestAdapter.create(idempotency_key=confirmation_id)` → mock / Google Sheets → SR ID spoken and shown on the action card.
- **Fix:** `get_service` → `run_diagnostics` (read-only) + `search_knowledge` → `propose_remote_fix` → read-back → confirmation → guard → `NetworkOpsAdapter.execute` → the guard immediately runs `diagnose` again and stores `post_check` → the model says whether the fix worked; if not, it proposes an SR (Raise path).

## 6. Main sequence (hero: ONT LOS → area fault → SR)
```mermaid
sequenceDiagram
  autonumber
  actor E as Field engineer
  participant W as Web client
  participant R as Relay (Cloud Run)
  participant G as Gemini Live
  participant K as Retriever + Firestore
  participant A as Adapters (ops-mock / Sheets)
  E->>W: "SVC-88107, ONT la LOS red light, customer offline. Enna pannanum?"
  W->>R: PCM stream + client VAD end marker
  R->>G: realtime audio
  G-->>R: input transcription + filler audio
  G->>R: toolCall get_service(SVC-88107)
  R->>A: NetworkOpsAdapter.get_service
  G->>R: toolCall search_knowledge(query_original, query_en, service_id)
  R->>K: embed x2 (one batch) + KNN + RRF
  K-->>R: top-5 chunks (SOP EN, NOC chat TA, ticket EN)
  R-->>W: citations event
  G-->>R: Tanglish answer audio + transcript (ladder safety first)
  R-->>W: audio, transcript, latency
  E->>W: interrupts: "remote-a check pannu"
  G-->>R: interrupted
  R-->>W: flush playback
  G->>R: run_diagnostics(SVC-88107, line)
  R->>A: diagnose → LOS, -31 dBm
  G->>R: get_open_requests(cabinet CAB-C14)
  G->>R: propose_service_request(team fibre, P1, CAB-C14)
  R->>K: write pending_actions
  R-->>W: action card PENDING
  G-->>E: spoken read-back
  E->>W: "Sari, confirm"
  G->>R: confirm_action(confirmation_id, confirm)
  R->>R: ConfirmationGuard checks
  R->>A: ServiceRequestAdapter.create
  A-->>R: SR-20418
  R-->>W: action card DONE
  G-->>E: "SR-20418 fibre team-ku pottachu"
```

## 7. Components
| Component | Responsibility | Tool/Tech | Why |
|---|---|---|---|
| Web client | Mic, playback, barge-in flush, panels, typed fallback | TS + Vite on Firebase Hosting | Static, fast, works on a phone |
| Auth | Identify the engineer | Firebase Auth | ID token checked on the server |
| voice-relay | Live session, tools, guard, post-check, metrics | Cloud Run, FastAPI, google-genai | Service-account auth, full control |
| Voice model | Dialogue, intent, tool calls, synthesis | Gemini Live native audio (Vertex AI) | Native barge-in, VAD, transcripts |
| Retriever | Dual-query KNN + RRF, service-tag and cabinet boost | Vertex AI embeddings + Firestore vector search | Fast, one database |
| Guard | Two-step write gating, domain validation, post-check after remote fixes | Python + Firestore | Safety enforced in code |
| Adapters | SRs + van stock (mock / Google Sheets); network ops (mock) | Cloud Run ops-mock + Sheets API | Switch by config; no secrets (service-account auth) |
| Ingest | Chunk, enrich, embed | Cloud Run Job + Gemini Flash | Repeatable |
| Eval | Recall, voice replay, judge | Python + Gemini Pro | Evidence |

## 8. Non-functionals
See the Stage 4 design: latency budget, failure modes, security. Privacy addition for this domain: services are referenced only by service ID; no customer names, phone numbers or addresses exist in the seed data, corpus, logs or Sheets. DOC-1 replaces estimates with measured values from `docs/eval-report.md`.
