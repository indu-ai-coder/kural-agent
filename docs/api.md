# API and Protocol Reference

The source of truth is `contracts/`. This doc explains it. Keep the two in sync.

## 1. Client ↔ relay WebSocket: `wss://<relay>/ws`
Schema: `contracts/ws-protocol.schema.json`
Liveness: `GET /health` (and `GET /healthz` locally; Cloud Run reserves some paths ending in "z") returns `{"status":"ok"}`.

**Frames**
- **Binary, client → relay:** raw PCM16 LE mono **16 kHz**, 20–40 ms per frame (640–1280 bytes).
- **Binary, relay → client:** raw PCM16 LE mono **24 kHz** model audio.
- **Text:** JSON control/event messages with a `type` field.

**Handshake**
1. Client opens the WS and sends `{"type":"start","id_token":"<firebase>","resume_handle":null,"client_info":{...}}` as the first message (within 5 s or the server closes with code 4401).
2. Relay verifies the token, opens the Live session, replies `{"type":"ready","session_id":"..."}`.
3. Client starts streaming audio frames.

**Client → relay messages:** `start`, `text` (typed fallback), `vad_end` (client energy-VAD end-of-speech, with `t_client_ms`), `playback_started` (first audio chunk of a turn played, with `t_client_ms`), `ui_decision` (Confirm/Cancel tapped on the action card; it goes through the same `ConfirmationGuard.confirm` as a spoken yes, with `via="ui"`, so it may come in the proposal's own turn; the relay then sends the model a short note with the outcome (`prompts/ui_decision_note_v1.md`), which starts a turn with no user transcript and can never count as a spoken yes), `stop`.

**Relay → client messages:** `ready` (incl. `resume_handle` and `backends` {sr, stock, netops}), `transcript` (role user|agent, partial/final, `lang` on finals), `resume_update` (latest resumption handle), `go_away` (reconnect now), `interrupted`, `turn_complete`, `tool` (name, status, ms), `citations`, `action_update` (on every guard state change: `pending` with `readback_text` + `payload` for the card, then `committed` with `external_id`/`url`/`backend`/`post_check`, `refused` with `reason` (status stays pending), `cancelled` (also `reason="superseded"` when a newer proposal replaces it: only one action is pending per session, the one on the card), `expired` (also from a 30 s per-session timer) or `failed`), `latency`, `reconnecting`, `error`.

**Web client sign-in (T15, decision 53).** Google sign-in (Firebase Auth JS SDK, `signInWithPopup`, any Google account) gates the app: there is no Start while signed out. Each connect and reconnect asks the SDK for a valid ID token (`getIdToken()`) and sends it only in `start`; nothing else stores, logs or puts it in a URL (the SDK owns persistence). If the relay closes with **4401**, the client force-refreshes the token (`getIdToken(true)`) and retries once; a second 4401 signs the user out and shows "Please sign in again". The retry budget resets once a session reaches `ready`. Without a microphone (or with permission denied) the session stays usable through typed `text`.

**Typed fallback:** a `text` message starts a new user turn; its text is used as that turn's user transcript (for the guard and metrics), exactly like a final voice transcript.

**Latency (TTFA)** is measured **on the client**: `playback_started.t_client_ms − vad_end.t_client_ms` for the same turn (the client may also send `ttfa_ms` itself, which then wins). **Web client (T14, decision 51):** the mic streams 20 ms frames continuously, silence included (never stopped at `vad_end`). `vad_end` and `playback_started` are sent **once per turn**, together, when the reply's first chunk starts playing. `vad_end` then carries the end of the latest **real** speech segment the relay actually heard: segments shorter than `VAD.MIN_SEGMENT_MS` (250 ms) are blips, and a segment counts only if a partial user transcript arrived after it began; a transcribed blip (a short word said over Kural, e.g. "Stop.") is used only when no real heard segment exists. So a cough or click while waiting for the reply cannot shorten the TTFA. On `interrupted` the client logs how long the flush took (`barge-in: … flushed N ms after interrupted`). Typed turns send no `vad_end`; their `ttfa_ms` counts from sending the `text`. On `interrupted` the player stops every scheduled buffer at once and drops late audio of that turn. The client sends both to the relay, which merges them with server hop timings into the `latency` event and the `turns` doc.

**Per-turn metrics (T13, decision 50).** Exactly one `latency` event and one `turns` doc per **user** turn. A turn closes when the next user turn starts, when the session ends, or after `METRICS_FINALIZE_GRACE_S` of quiet following a `turn_complete` with no tool still running (the model often answers in parts: an acknowledgement, tools, then the answer).
- `hops.relay_first_audio_ms`: user speech end on the server (the latest of the last mic frame with peak ≥ `METRICS_SPEECH_PEAK`, a typed message, or the `vad_end` receipt) → first model audio frame.
- `hops.tool_total_ms`, `retrieval_ms`, `embed_ms`, `knn_ms` (summed over the turn's searches), `adapter_ms` (time inside ops/Sheets adapter calls).
- `grounded` = `search_knowledge` ran in the turn.
- `cost_est_usd` = the turn's Live usage × `PRICE_*_PER_M`. Live sends one usage block per model response, and its prompt count includes the conversation so far, so a turn's usage is the sum of its blocks; thinking tokens are billed at the text-output rate.
- `readback_matched` (this turn, if it proposed an action) and the session's `readback_checks`, `readback_mismatches`, `readback_mismatch_rate` (decision 48).
- The `turns` doc adds `tools[]`, `citations[]`, `usage{}`, `readback{matched, missing, conflicts}`, `outcome` (`answered|fixed|escalated`), and `transcript_in/out` only when `STORE_TRANSCRIPTS=true`.
- At close, the `sessions` doc gets `readback_checks`, `readback_mismatches`, `resolved` (a grounded answer was spoken, or a remote fix had post_check ok), `escalated` (an SR was committed) and `outcome` (`escalated` > `resolved` > `open`): the first-time-fix proxy.

**Close codes:** 4401 auth failed, 4408 start timeout, 4429 rate limited, 4500 upstream (Live) error, 4000 normal.

**Relay-side resilience (T10, decision 38).** The client socket survives Live reconnects:
- `go_away` from Live → the relay forwards `go_away`, then resumes the Live session with the latest resumption handle at the next turn boundary (never cutting a reply), or 3 s before the deadline.
- An abnormal Live close (1006 and other transient codes, dropped sockets) → `reconnecting {attempt}` to the client, back off 0.5 / 1 / 2 s, resume with the latest handle. After 3 failed attempts: `error` and close 4500.
- Audio that arrives during a reconnect is dropped as stale; typed `text` is kept.
- `ready` is always the first event after `start` (it is sent on the first successful Live connect), and `resume_update` carries every new handle (also stored on the `sessions` doc).
- Browser `Origin` must be in ALLOWED_ORIGINS (otherwise 4401). Non-browser clients send no Origin and still need a valid token.

### Events timeline: one full hero turn (S01, from a live local run)
What the web client sends (→) and receives (←) for "SVC-88107 ONT la LOS red light, enna pannanum?" (times are client ms, abridged; binary audio frames shown as `[audio]`). The UI panel each event feeds is in brackets.

```text
→ {"type":"start","id_token":"<Firebase ID token>","resume_handle":null,"client_info":{...}}
← {"type":"ready","session_id":"…","model_id":"gemini-3.8-live","backends":{"sr":"mock","stock":"mock","netops":"mock"}}   [header: pill Listening, model, backend badge]
→ [audio] 20 ms PCM16 frames, continuously (silence too)
← {"type":"transcript","turn_id":4,"role":"user","text":"எஸ்விசி 88107","final":false}                [conversation: partial bubble; header: Visit SVC-88107]
← {"type":"tool","turn_id":4,"name":"get_service","status":"started"}                                  [tool line; pill Thinking]
← {"type":"tool","turn_id":4,"name":"run_diagnostics","status":"started"}
← {"type":"transcript","turn_id":4,"role":"user","text":"எஸ்விசி 88107","final":true,"lang":"ta"}     [bubble final, tag TA]
← {"type":"tool","turn_id":4,"name":"run_diagnostics","status":"ok","ms":2382}                        [tool line: 📡 run_diagnostics 2382 ms]
← {"type":"citations","turn_id":4,"items":[{"chunk_id":"CHAT-20261118-NOC#001","source_type":"chat","lang":"mixed",…}]}   [sources: 💬 Chat, TA + EN; from get_service related_incidents]
← {"type":"tool","turn_id":4,"name":"get_service","status":"ok","ms":5552}
← {"type":"tool","turn_id":4,"name":"search_knowledge","status":"started"}
← [audio] model reply starts                                                                              [pill Speaking]
→ {"type":"vad_end","t_client_ms":82570.9}                                                               (once per turn, sent with ↓)
→ {"type":"playback_started","turn_id":4,"t_client_ms":92914.6,"ttfa_ms":10343.7}
← {"type":"transcript","turn_id":4,"role":"agent","text":"-31.2 dBm, adhu LOS. NOC chat-la CAB-C14 splitter alarm, 9 customers LOS-la irukkanga.","final":true,"lang":"tanglish"}   [agent bubble; the NOC chat card is highlighted]
← {"type":"citations","turn_id":4,"items":[{"chunk_id":"SOP-FTTH-07#004","source_type":"sop",…},…]}  [sources: SOP card added]
← {"type":"tool","turn_id":4,"name":"search_knowledge","status":"ok","ms":3971}
← {"type":"turn_complete","turn_id":4}                                                                   (the model may answer in parts: several turn_complete per user turn)
← {"type":"transcript","turn_id":4,"role":"agent","text":"SOP padi CAB-C14 street cabinet-la power level-a check pannunga.","final":true,"lang":"tanglish"}
← {"type":"turn_complete","turn_id":4}
← {"type":"latency","turn_id":4,"ttfa_ms":10343.7,"hops":{"relay_first_audio_ms":1765,"tool_total_ms":11905.6,"retrieval_ms":3970.3,"embed_ms":2080.4,"knn_ms":1889.6,"adapter_ms":7243.9},"grounded":true,"cost_est_usd":0.019342,"readback_checks":0,"readback_mismatches":0}   [latency strip: T4 · 10.3 s, red; tap for hops]
```
Then the Raise flow on the next turns: `action_update` `pending` (card shows the guard's exact `readback_text`, Confirm/Cancel) → the engineer says "ஆமாம்" or taps Confirm (`ui_decision`) → `action_update` `committed` with `external_id` "SR-20001" and `url` (card: "Raised SR-20001", linked). For a remote fix the committed card shows the RA ID plus `post_check`: "✓ verified" (flag ok) or "✗ not fixed".
Tool times above are from a laptop far from us-central1; T18 re-measures on Cloud Run.

## 2. Relay ↔ Gemini Live (google-genai SDK, `vertexai=True`)
Field names below were checked against `google-genai` 3.6.1 on Day 1 (T01); `spike/live_cli.py:build_config` is the working version.
```python
config = types.LiveConnectConfig(
    response_modalities=[types.Modality.AUDIO],
    system_instruction=prompts.load("live_system", settings.prompt_live_system),
    tools=[types.Tool(function_declarations=load_tools("contracts/tools.json"))],
    input_audio_transcription=types.AudioTranscriptionConfig(),
    output_audio_transcription=types.AudioTranscriptionConfig(),
    speech_config=types.SpeechConfig(voice_config=...),  # LIVE_VOICE_NAME if set
    realtime_input_config=types.RealtimeInputConfig(
        automatic_activity_detection=types.AutomaticActivityDetection(
            silence_duration_ms=settings.vad_silence_ms
        )
    ),
    context_window_compression=types.ContextWindowCompressionConfig(
        sliding_window=types.SlidingWindow()
    ),
    session_resumption=types.SessionResumptionConfig(handle=resume_handle),
)
# send:    session.send_realtime_input(audio=types.Blob(data=pcm, mime_type="audio/pcm;rate=16000"))
#          session.send_realtime_input(text=...)   (typed fallback; verified in T01)
# receive: `async for msg in session.receive()` ends after each turn_complete, so wrap it in
#          `while True`. Output audio arrives as mime "audio/pcm" (24 kHz PCM16 mono).
#          server_content.model_turn.parts[].inline_data (audio), server_content.interrupted,
#          server_content.input_transcription / output_transcription, server_content.turn_complete,
#          tool_call.function_calls[], session_resumption_update, go_away, usage_metadata
# tools:   seen in T02/T03: tool_call names can arrive with a made-up namespace (gemini-3.8-live:
#          `default_api:`, `thinker:`, `thendral_connect:`), so strip everything up to the last ':'.
#          Both models also call tools that are only named in the prompt, so answer unknown
#          names with an error result instead of dropping the call.
# reply:   session.send_tool_response(function_responses=[types.FunctionResponse(id=..., name=..., response={...})])
```

## 3. Tools (Live function declarations)
`contracts/tools.json` (v2.2): reads `search_knowledge`, `get_service`, `run_diagnostics`, `check_van_stock`, `get_open_requests`; writes (two-step, via the guard) `propose_service_request`, `propose_remote_fix`, then `confirm_action`. Read tools get `TOOL_TIMEOUT_S`; write tools get `WRITE_TOOL_TIMEOUT_S` (the adapter write plus, for a fix, the post-check), and `confirm_action` runs shielded, so a timeout never leaves the stored status and the screen out of step. An uncertain write (timeout/5xx) is retried at once with the same key; if still uncertain the model hears `checking` and the relay re-checks in the background, sending the final result as a note (decision 47). The guard rules are in `contracts/data-models.md §4` (`src/kural/relay/guard.py`, `guard_tokens.py`). A committed `remote_fix` result includes `post_check` (diagnostics re-run by the relay). *(Stretch, only when `ENABLE_FIELD_NOTES=true`)* `capture_field_note` from `contracts/tools_stretch.json`. `get_service` may also return the optional `related_incidents` + `related_incidents_note`: up to `RELATED_INCIDENTS_MAX` dated chats/tickets whose cabinet tag equals the service's cabinet, newest first, none older than `RELATED_INCIDENTS_MAX_AGE_DAYS` before the newest chat/ticket in the corpus; never for DTH. They are framed as context, not a cause, and are also emitted as a `citations` event. An exact Firestore tag lookup in the relay, no embedding or LLM (decisions 41, 42). Result shapes: `contracts/data-models.md §Tool results`.

## 4. Mock field-ops REST API
`contracts/ops-mock.openapi.yaml` (v2.1, decision 29): services, diagnostics, remote fixes, van stock, service requests. Diagnostic flag rules and remote-fix effects are in `contracts/data-models.md` §1; DTH services have `cabinet_id: null`. An SR created with only a `service_id` stores that service's cabinet. Demo pages outside the contract: `/ui/service-requests`, `/ui/service-requests/{sr_id}`, `/ui/services/{service_id}` (line state before/after each fix). Seed or reset with `uv run python scripts/seed.py --reset` (emulator) or `--reset --yes` (real database). Private Cloud Run service; the relay calls it with a Google ID token (service-to-service IAM).

## 5. Google Sheets backend (`SR_BACKEND=sheets`, T19, decision 62)
Service requests become rows of the `ServiceRequests` tab of "Kural Field Ops" (columns in `contracts/data-models.md §3`); the tool and WS shapes do not change (`ready.backends.sr` = `"sheets"`, `action_update.backend` = `"sheets"`). `sr_id` = `SR-<20000 + data row>` (sheet row 2 = SR-20001), so an ID tells you the row; `url` opens the sheet at that row (`…/edit#gid=<tab gid>&range=A<row>`). Create looks up the `idempotency_key` column (the guard's `confirmation_id`) before appending, so a replay returns the same SR. The service must exist (checked through the NetworkOpsAdapter); an SR with only a `service_id` stores that service's cabinet, so `list_open` by cabinet and the duplicate-SR rule (decision 49) work as on ops-mock. Calls: `ADAPTER_TIMEOUT_S` reads, `ADAPTER_WRITE_TIMEOUT_S` writes, one retry on 429/5xx (an append only on 429; a 5xx or timeout on an append is uncertain and the guard's same-key retry finds the row if it landed). Known limits: `get_service.open_requests` and ops-mock's `/ui` pages count ops-mock SRs only; two relay instances appending at the same moment may race (the row is then relabelled with its real row's ID). Setup and demo reset: `scripts/sheets_setup.py [--reset]`.
