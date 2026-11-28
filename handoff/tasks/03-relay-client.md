# Day 3 (Wed 25 Nov): relay and client core

---
## T10 · R-1 + R-5 · Relay WebSocket service with Live session manager

**Context:** The spike (`spike/live_cli.py`) proved the Live session config. Now it moves into a production service. Protocol: `docs/api.md §1` and `contracts/ws-protocol.schema.json`. Models in `kural.shared.models`.

**Goal:** `kural.relay.main:app` (FastAPI) exposes `GET /healthz` and `WS /ws`. One client WS maps to one Gemini Live session.

**Files:** `src/kural/relay/{main.py,ws_handler.py,live_session.py,auth.py,session_store.py,tools.py,lang_tag.py}`, `Dockerfile.relay`, `tests/relay/test_ws_handler.py`, `tests/fakes/fake_live.py` (**FakeLiveSession**: scripted server messages, records what was sent).

**Behaviour**
- `auth.verify_id_token(token)` uses firebase-admin; the first message must be `start` within 5 s (close 4408), invalid token closes 4401; origin checked against `ALLOWED_ORIGINS`.
- `LiveSessionManager`: opens `client.aio.live.connect` with the config in docs/api.md §2 (system instruction from `prompts.load("live_system", PROMPT_LIVE_SYSTEM)`, tools from `contracts/tools.json` via `tools.load_declarations()`), and runs three asyncio tasks: **uplink** (client binary frames → `send_realtime_input` audio; `text` → text input), **downlink** (model audio → client binary; transcripts → `transcript` events; `interrupted` → event; `turn_complete` → event; `tool_call` → dispatcher; `session_resumption_update` → store handle in `sessions`; `go_away` → log), **watchdog** (cancel everything on disconnect).
- Turn counter and transcript rules exactly as `contracts/data-models.md §4 (Turn and transcript rules)`: a typed `text` message also starts a turn and becomes that turn's user transcript. Tag final transcripts with `lang` via `lang_tag.py` (§6).
- Forward every `session_resumption_update` to the client as `resume_update`, include the latest handle in `ready` on resume, and send `go_away` when the Live session signals it (T21 builds the client reconnect on top).
- Load only `contracts/tools.json`; load `contracts/tools_stretch.json` too only when `ENABLE_FIELD_NOTES=true`.
- Tool dispatch interface: `ToolDispatcher.handle(fc, ctx) -> dict` (implemented in T11; for now a stub returning `{"error":"not_implemented"}`), and always reply with `send_tool_response` including the function call `id`.
- `sessions` doc created at `ready` and closed on disconnect.
- Send `ready` with `session_id`, `model_id`, `backends` ({sr, stock, netops}).

**Acceptance:** with FakeLiveSession: start → ready; audio frames forwarded; model audio relayed as binary; interrupted relayed; a tool call is answered with the matching id; bad token → 4401. A manual local run with the real model works from a simple Python WS client (`scripts/ws_cli.py`, which streams a WAV and plays the reply).

**Tests:** above cases + start timeout + origin rejection.

**Do not:** block the event loop; keep conversation state only in memory beyond the socket lifetime (handles and metrics go to Firestore); put prompt text in Python.

---
## T11 · R-2 · Tool dispatcher: knowledge, service, diagnostics, stock, open SRs

**Context:** T06 retriever and T09 adapters exist. Tool result shapes: `contracts/data-models.md §2`.

**Goal:** `ToolDispatcher` routes `search_knowledge`, `get_service`, `run_diagnostics`, `check_van_stock`, `get_open_requests` (writes come in T12), validates args with pydantic, times each call, emits `tool` and `citations` events to the client, and returns compact results.

**Files:** `src/kural/relay/dispatcher.py`, `src/kural/relay/tool_handlers/{knowledge.py,service.py,diagnostics.py,stock.py,requests.py}`, `tests/relay/test_dispatcher.py`.

**Details:** unknown tool / invalid args → `{"error":"invalid_arguments","instruction":"..."}` (never raise into the Live loop); per-tool timeout 3 s; `citations` event includes every returned chunk; record `citations[chunk_id]` and timings on the turn context; empty retrieval → `{"results":[],"note":"none relevant"}`.

**Acceptance:** with fakes: each tool returns the contract shape; citations event emitted; timeout produces the error shape. Local real run: the hero question gives a grounded Tanglish answer with 2+ citations on screen (or in the ws_cli log), and "remote-a check pannu" returns the LOS diagnostics.

**Do not:** call adapters' write methods (`ServiceRequestAdapter.create`, `NetworkOpsAdapter.execute`) here; never put customer names or phone numbers in tool results.

---
## T12 · R-3 · ConfirmationGuard + propose/confirm tools

**Context:** Safety-critical. The spec is **exactly** `contracts/data-models.md §4`. CLAUDE.md §8 rule 1.

**Goal:** `src/kural/relay/guard.py` (`ConfirmationGuard.propose / confirm / expire_stale`), `guard_tokens.py`, handlers for `propose_service_request`, `propose_remote_fix`, `confirm_action`; `ui_decision` messages from the client go through the **same** `confirm` path with `via="ui"`.

**Files:** `src/kural/relay/guard.py`, `src/kural/relay/guard_tokens.py`, `src/kural/relay/tool_handlers/actions.py`, `tests/relay/test_guard.py`, `tests/relay/test_guard_tokens.py`.

**Details:** pending actions persisted in Firestore inside transactions (status changes are atomic); `readback_text` built from templates per action type (the `reprovision_ont` template always warns about ~2 minutes offline); after a committed `remote_fix` the guard runs `diagnose` and stores/returns `post_check` (data-models §4 step 5); emit `action_update` on every state change; `expire_stale` runs on each confirm and on a 30 s timer per session.

**Tests (write first):**
- happy path voice (`"sari, podunga"` in a later turn) → committed, adapter called once with key = confirmation_id
- remote fix committed → `diagnose` called once after `execute`; `post_check` in the tool result and in `action_update`
- domain validation: unknown service → propose refused (`validation`); `resync_dth_entitlement` on an FTTH service → refused; `change_wifi_channel` with channel 13 on 2.4 GHz → refused; SR without service_id or cabinet_id → refused
- voice yes in the same turn as propose → refused; **UI confirm in the same turn → committed**
- no affirmation ("hmm", "what?") → refused
- affirmation + negation ("ok wait venam") → refused
- Tamil script affirmation (`சரி`) → committed
- expired → expired; other session's id → not_found; already committed → refused `already_decided` (no second adapter call); stored status stays `pending` after a refusal (refused is never stored)
- cancel → cancelled, no adapter call
- UI confirm → committed without a transcript
- MAX_WRITES_PER_SESSION reached → propose returns the propose-refused shape (`rate_limited`), nothing stored; failed writes don't count toward the limit
- "problem illa, podunga" → committed (neutral phrase); "illai, venam" → refused; `ஓகே` → committed
- typed text "ok confirm" in a later turn → committed
- `created_by` sent to the adapter is `user-<12-char hash>`, never the raw uid
- adapter failure → failed, emits action_update(failed), model gets the error shape
- token matcher: whitespace/punctuation tokenisation, **no `\b` regex** ("okay" yes; "book" no; `சரி` intact), NFC normalisation

**Acceptance:** all tests pass; there is **no** call path to adapter writes outside `guard.confirm` (add a test that greps the source for adapter `.create(` / `.execute(` calls outside guard.py and the adapters).

**Do not:** use an LLM in the guard; loosen the rules to make demos easier.

---
## T13 · R-4 · Metrics and latency tracker

**Context:** Latency must be **measured and visible** (D-2). Definition in `docs/api.md §1` (client TTFA) plus server hops.

**Goal:** `src/kural/relay/metrics.py` with `TurnMetrics` accumulation: server timestamps (last user audio frame received, first model audio frame sent, tool start/end, embed/knn/adapter ms), client `vad_end` / `playback_started` merge, `usage_metadata` tokens → `cost_est_usd` (rates from config `PRICE_AUDIO_IN_PER_M`, `PRICE_AUDIO_OUT_PER_M`, `PRICE_TEXT_IN_PER_M`, `PRICE_TEXT_OUT_PER_M`, already in `.env.example`). Emit a `latency` event at turn end; write a `turns` doc (transcripts only if `STORE_TRANSCRIPTS`).

**Files:** `src/kural/relay/metrics.py`, wire into `live_session.py` and `dispatcher.py`, `tests/relay/test_metrics.py`.

**Acceptance:** each turn produces exactly one `latency` event and one `turns` doc; grounded flag true when search_knowledge ran; cost estimate computed from usage.

**Do not:** log transcripts at INFO level when STORE_TRANSCRIPTS is false.

---
## T14 · C-1 · Web client audio core

**Context:** `web/` Vite TS skeleton from T00. Protocol `docs/api.md §1`.

**Goal:** browser mic → relay → speaker with clean barge-in.

**Files:** `web/src/audio/capture-worklet.ts` (AudioWorkletProcessor: downsample the device rate to 16 kHz, Float32 → PCM16 LE, 20 ms frames), `web/src/audio/capture.ts` (`getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,autoGainControl:true}})`), `web/src/audio/player.ts` (24 kHz PCM16 queue on an AudioContext; `flush()` stops all scheduled buffers immediately; reports the first chunk played per turn), `web/src/audio/vad.ts` (energy VAD → `vad_end` with `performance.now()`-based `t_client_ms`), `web/src/ws.ts` (connect, `start`, binary send, event dispatch, `playback_started`), tests in `web/src/**/*.test.ts` (vitest: resampler, PCM conversion, VAD thresholds, player flush logic with a fake AudioContext).

**Acceptance:** locally, speaking in the browser gets spoken replies; interrupting flushes playback in under 100 ms after the `interrupted` event; `vad_end` and `playback_started` are sent each turn.

**Do not:** use a UI framework; send audio before `ready`.

---
## T15 · C-2 · Firebase Auth sign-in

**Goal:** Google sign-in (Firebase Auth JS SDK) gates the app; the ID token goes in `start`; a token refresh happens on reconnect. A "Sign in" screen, then the main screen.

**Files:** `web/src/auth.ts`, `web/src/firebase.ts` (config from `VITE_FIREBASE_*`), `web/index.html` updates.

**Acceptance:** unauthenticated users can't start a session; the relay rejects a stale token with 4401 and the client re-auths once.

**Do not:** store tokens in localStorage manually (let the SDK handle persistence).
