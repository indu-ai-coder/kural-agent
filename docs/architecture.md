# Architecture

> Status: design baseline (Stage 4). DOC-1 on Day 6 updates it with as-built details and measured numbers.

## 1. Target user and setting
Maintenance technicians at CHN-1, a fictional auto-components plant near Chennai. They work on the shop floor with hands busy and machine noise around them, and they speak Tamil, Tanglish or English. The knowledge they need is spread across English SOPs and manuals, English tickets, Tamil/Tanglish shift-handover chats, and a mixed-language wiki.

## 2. Operational friction
Diagnosing a fault means walking to a terminal, searching several systems in English, asking the previous shift on chat, and then raising a work order in another system. Estimated time is 8–12 minutes per query; Day 6 replaces this with measured or sourced figures.

## 3. High-level diagram
```mermaid
flowchart LR
  subgraph CLIENT["Technician device - web app on Firebase Hosting"]
    MIC["Mic AudioWorklet<br/>16 kHz PCM, noiseSuppression, echoCancellation"]
    SPK["Playback 24 kHz<br/>flush on interrupt"]
    UI["Panels: transcript, citations,<br/>action card, latency per turn"]
    TXT["Typed fallback input"]
  end
  AUTH["Firebase Auth<br/>ID token"]
  subgraph RELAY["Cloud Run: voice-relay - FastAPI + google-genai SDK"]
    SM["Session manager<br/>resumption, compression"]
    TD["Tool dispatcher"]
    CG["Confirmation guard<br/>deterministic"]
    KR["Knowledge retriever<br/>dual query + RRF"]
    MET["Metrics and latency tracker"]
  end
  LIVE["Gemini Live native audio<br/>Vertex AI"]
  EMB["Vertex AI embeddings"]
  FS[("Firestore<br/>kb_chunks with vector index<br/>pending_actions, turns, sessions")]
  subgraph ACTIONS["Action adapters - same interface"]
    MOCK["Cloud Run: plant-systems-mock"]
    SHEETS["Google Sheets API<br/>work orders + inventory"]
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
  TD --> CG --> FS
  CG --> MOCK
  CG -. phase 2 .-> SHEETS
  MET --> FS
  ING --> EMB
  ING --> FS
```

## 4. Action execution path
Spoken intent → Live model picks a tool → `search_knowledge` (grounding) and/or `check_inventory` → `propose_work_order` writes a `pending_actions` doc and returns `readback_text` → model reads it back → user says "sari / confirm" (or taps Confirm) → `confirm_action` → **ConfirmationGuard** (deterministic checks) → `WorkOrderAdapter.create(idempotency_key=confirmation_id)` → mock / Google Sheets → WO ID spoken and shown on the action card.

## 5. Main sequence
```mermaid
sequenceDiagram
  autonumber
  actor T as Technician
  participant W as Web client
  participant R as Relay (Cloud Run)
  participant G as Gemini Live
  participant K as Retriever + Firestore
  participant A as Action adapter
  T->>W: "Line 3 conveyor motor romba heat aaguthu, enna pannanum?"
  W->>R: PCM stream + client VAD end marker
  R->>G: realtime audio
  G-->>R: input transcription + filler audio
  G->>R: toolCall search_knowledge(query_original, query_en, asset_id)
  R->>K: embed x2 (one batch) + KNN + RRF
  K-->>R: top-5 chunks (SOP EN, chat TA, ticket EN)
  R-->>W: citations event
  R->>G: toolResponse
  G-->>R: Tamil answer audio + transcript
  R-->>W: audio, transcript, latency
  T->>W: interrupts: "bearing stock irukka?"
  G-->>R: interrupted
  R-->>W: flush playback
  G->>R: check_inventory
  R->>A: InventoryAdapter.lookup
  G->>R: propose_work_order
  R->>K: write pending_actions
  R-->>W: action card PENDING
  G-->>T: spoken read-back
  T->>W: "Sari, confirm"
  G->>R: confirm_action(confirmation_id, confirm)
  R->>R: ConfirmationGuard checks
  R->>A: WorkOrderAdapter.create
  A-->>R: WO-1042
  R-->>W: action card DONE
  G-->>T: "WO-1042 create aagiduchu"
```

## 6. Components
| Component | Responsibility | Tool/Tech | Why |
|---|---|---|---|
| Web client | Mic, playback, barge-in flush, panels, typed fallback | TS + Vite on Firebase Hosting | Static, fast, Google-native |
| Auth | Identify the technician | Firebase Auth | ID token checked on the server |
| voice-relay | Live session, tools, guard, metrics | Cloud Run, FastAPI, google-genai | Service-account auth, full control |
| Voice model | Dialogue, intent, tool calls, synthesis | Gemini Live native audio (Vertex AI) | Native barge-in, VAD, transcripts |
| Retriever | Dual-query KNN + RRF | Vertex AI embeddings + Firestore vector search | Fast, one database |
| Guard | Two-step write gating | Python + Firestore | Safety enforced in code |
| Adapters | Mock / Google Sheets | Cloud Run mock + Sheets API | Switch by config; no secrets (service-account auth) |
| Ingest | Chunk, enrich, embed | Cloud Run Job + Gemini Flash | Repeatable |
| Eval | Recall, voice replay, judge | Python + Gemini Pro | Evidence |

## 7. Non-functionals
See the Stage 4 design: latency budget, failure modes, security. DOC-1 replaces estimates with measured values from `docs/eval-report.md`.
