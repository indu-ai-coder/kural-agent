# Day 5 (Fri 27 Nov): real backends, hardening, eval (code freeze at 21:00)

Start T19/T20 only if the Thursday 18:00 checkpoint was GO (see docs/decisions.md). Real backend = **Google Sheets** (decision 19).

**Human prep (10 min, before T19):** create a Google Sheet named "Kural Field Ops" with tabs `ServiceRequests` and `VanStock` (headers per `contracts/data-models.md §3`); share it with the relay service account (`kural-relay@<project>.iam.gserviceaccount.com`) **and** with your own account as Editor; put its ID in `SHEETS_SPREADSHEET_ID`. For local runs, your ADC user must also have access (it does if you own the sheet). ADC needs the Sheets scope locally: `gcloud auth application-default login --scopes=openid,https://www.googleapis.com/auth/userinfo.email,https://www.googleapis.com/auth/cloud-platform,https://www.googleapis.com/auth/spreadsheets`.

---
## T19 · A-3 · Sheets ServiceRequestAdapter (+ shared Sheets client)

**Context:** Adapter contract and Sheets mapping in `contracts/data-models.md §3`. Contract suite `tests/adapters/contract.py`.

**Goal:** `src/kural/relay/adapters/sheets_client.py` (thin async wrapper over the Sheets v4 API using `google-api-python-client` + `google.auth.default(scopes=[spreadsheets])`, run in `asyncio.to_thread`; 3 s timeout; one retry on 429/5xx) and `src/kural/relay/adapters/sheets_service_requests.py` implementing `ServiceRequestAdapter` (create with idempotency-key lookup, `SR-<20000+row>`, deep-link URL to the row; `list_open` by service or cabinet and status). `SR_BACKEND=sheets` selects it.

**Files:** the two modules above, `scripts/sheets_setup.py` (creates the tabs and headers if missing, seeds `VanStock` from `data/seed/van_stock.json`, prints the sheet URL), `tests/adapters/test_sheets_service_requests.py` (contract suite against an in-memory fake Sheets service + `@pytest.mark.live` against the real sheet).

**Acceptance:** contract suite passes on the fake and (live) on the real sheet; with `SR_BACKEND=sheets`, saying "sari, confirm" in the hero flow appends a visible row; idempotent replay returns the same `sr_id`; the action card link opens the row.

**Do not:** use API keys or download service-account key files; add Sheets-specific logic outside `adapters/`.

---
## T20 · A-4 · Sheets StockAdapter

**Goal:** `src/kural/relay/adapters/sheets_stock.py` implementing `StockAdapter` on the shared client: lookup scans `VanStock` (cache 10 s), filtered by service type. `STOCK_BACKEND=sheets` selects it. (Read-only: there is no reservation write in the telecom scope.)

**Files:** the module, tests with the fake Sheets service + contract suite.

**Acceptance:** with `STOCK_BACKEND=sheets`, "patch cord stock irukka?" is answered from the sheet; editing a qty cell live changes the next answer (good video moment: show the sheet side by side).

**Note:** row-level races are acceptable for the demo; document this limitation in docs/architecture.md.

---
## T21 · R-6 · Resilience: reconnect, resumption, timeouts

**Goal**
- Client: auto-reconnect with backoff (0.5, 1, 2, 4 s; max 5), send `start` with the latest handle received in `resume_update` (or `ready`); on `go_away`, reconnect immediately; UI "reconnecting" state; keep the conversation panel.
- Relay: on `start` with a handle, open the Live session with `SessionResumptionConfig(handle=...)`; store the latest handle on every `session_resumption_update`; forward `go_away` to the client (message already defined in T10); context-window compression on.
- Adapter timeout (3 s) + one retry, then a `failed` action_update and the spoken error shape; pending action stays retryable.
- Cloud Run 60-min WS limit: client proactively reconnects at 55 min.

**Files:** `web/src/ws.ts`, `src/kural/relay/live_session.py`, tests with FakeLiveSession (resume handle passed; go_away triggers the client message).

**Acceptance:** killing the WS mid-conversation → reconnect within 3 s, the agent still remembers the service being discussed (resumption) or, if the handle is invalid, starts a fresh session gracefully.

---
## T22 · E-1 · Voice eval harness + judge

**Context:** `data/eval/voice_scenarios.yaml`, audio in `data/eval/audio/`, judge prompt `prompts/eval_judge_v2.md`, report `docs/eval-report.md`.

**Goal:** `uv run python -m kural.eval.voice --scenarios data/eval/voice_scenarios.yaml --relay $RELAY_WS_URL --conditions quiet,noisy` runs each scenario through the **deployed relay** using a headless WS client (reuse `scripts/smoke.py` internals: real-time pacing, interrupt_at_ms support), collects events plus the `turns` docs, calls the judge per agent turn, and computes every metric in the eval-report summary table (intent/slot = expected tool + key args; task completion = expected end state; unconfirmed writes from pending_actions; barge-in stop from events; TTFA p50/p95 plain vs grounded; cost per resolved query from turns). Writes the report between markers `<!-- voice:start -->` / `<!-- voice:end -->` and a CSV in `eval/out/`.

**Files:** `src/kural/eval/{voice.py,judge.py,metrics.py,ws_client.py}`, tests for metric calculations with fixture data.

**Acceptance:** one command produces the full report; re-runs are comparable; the judge output is stored for human spot-checks (`eval/out/judge_<run>.jsonl`).

**Then (human, E-2):** spot-check 20% of judge scores (record the agreement %), write `live_system_v3.md` (tuned from v2) / tune VAD, re-run, log before → after in `docs/prompt-log.md`.

---
## T23 · X-1 · (STRETCH) Knowledge capture: `capture_field_note`

Only if eval targets are met by 16:00.
**Goal:** set `ENABLE_FIELD_NOTES=true` to expose `capture_field_note` (from `contracts/tools_stretch.json`). It acts as the **propose** step: the guard creates a pending action with action_type `capture_note` (already in the contract enum) and returns `confirmation_id` + `readback_text`; after `confirm_action` it stores a `field_notes` doc (`pending_review`); a minimal `/ui/review` page on ops-mock lists notes with "approve" → runs ingest for that note as source_type `wiki`, lang from the note.
**Acceptance:** a spoken tip becomes searchable after approval (shown in the video as the bonus).
