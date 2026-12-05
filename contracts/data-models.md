# Data Models and Internal Contracts

Implement these as pydantic v2 models in `src/kural/shared/models.py` and Python Protocols in `src/kural/relay/adapters/base.py`. This file is the spec.

Domain (decisions 21–22): field engineers of a **fictional** broadband and DTH operator, "Thendral Connect", in its Chennai South zone (`CHS`). Customers are identified **only by service ID**: no names, phone numbers or addresses anywhere in the system.

## 1. Firestore collections

| Collection | Doc ID | Fields | Written by |
|---|---|---|---|
| `kb_docs` | `doc_id` | source_type, title, lang, uri, service_tags[], cabinet_ids[], doc_date (ISO, chats/tickets only, else null), updated_at | ingest |
| `kb_chunks` | `chunk_id` = `{doc_id}#{n:03d}` | doc_id, source_type (`sop\|manual\|ticket\|chat\|wiki`), title, lang (`en\|ta\|mixed`), text, summary_en, service_tags[] (`ftth\|wifi\|dth`), cabinet_ids[], safety_critical (bool), uri, doc_date (ISO `YYYY-MM-DD` for chats/tickets, from the chat ID or the ticket's `Date:` line; else null; decision 42), **embedding: Vector(EMBEDDING_DIM)**, content_hash (sha256 of text + doc metadata + enrich model/prompt version + embedding model/dim; unchanged → not re-embedded), updated_at | ingest |
| `services` | `service_id` | service_type (`ftth\|dth`), plan, zone, area, cabinet_id (`CAB-C11`…`CAB-C16`; **null for DTH**, which has no street cabinet), devices[{device_id, kind (`ont\|router\|mesh\|stb\|lnb\|dish`), model}], status (`active\|suspended`) | seed |
| `mock_line_state` | `service_id` | ont_status (`online\|los\|offline`), optical_rx_dbm, wifi{band, channel, neighbours_on_channel, clients, mesh_backhaul (`ok\|weak\|null`)}, dth{signal_quality_pct, entitlement_ok, stb_error}, after{`<action>`: {field overrides applied after that remote fix's default effect}}, updated_at | seed / ops-mock |
| `mock_van_stock` | `{location}:{part_no}` | part_no, name, name_ta, qty, location (`VAN-xx` or `STORE-CHS`), compatible_service_types[], lead_time_days | seed / ops-mock |
| `mock_service_requests` | `sr_id` | ServiceRequest (see OpenAPI) + idempotency_key | ops-mock |
| `mock_remote_actions` | `action_id` | RemoteAction (see OpenAPI) + idempotency_key | ops-mock |
| `mock_idempotency` | key | response_json, created_at | ops-mock |
| `mock_counters` | `service_requests` \| `remote_actions` | next (int; SR-20001…, RA-0001…, incremented in a transaction) | ops-mock |
| `pending_actions` | `confirmation_id` (`ca_` + 12 chars) | session_id, uid_hash, action_type (`create_service_request\|remote_fix\|capture_note`), payload, readback_text, propose_turn (int), status (`pending\|committed\|cancelled\|expired\|failed`; *refused is an outcome, never stored*), refusals (int), expires_at, external_id, url, backend, post_check (remote_fix only), created_at, decided_at, decided_via (`voice\|ui`) | relay guard |
| `sessions` | `session_id` | uid_hash, model_id, started_at, ended_at, turns, writes_committed, resume_handle, lang_counts{}, readback_checks, readback_mismatches, resolved, escalated, outcome (`resolved\|escalated\|open`; T13 first-time-fix proxy, written at close) | relay |
| `turns` | `{session_id}_{turn:04d}` | session_id, turn_id, ended_at, lang_detected, transcript_in, transcript_out (only if STORE_TRANSCRIPTS), tools[{name, ms, status}], citations[chunk_id], ttfa_ms (client), hops{relay_first_audio_ms, tool_total_ms, retrieval_ms, embed_ms, knn_ms, adapter_ms}, grounded (search_knowledge ran), usage{input_audio_tokens, output_audio_tokens, input_text_tokens, output_text_tokens, thinking_tokens}, cost_est_usd, readback{matched, missing, conflicts} (turns that proposed), readback_checks / readback_mismatches (session so far), outcome (`answered\|fixed\|escalated`). Exactly one per user turn (T13, decision 50) | relay metrics |
| `field_notes` *(stretch)* | auto | service_type, cabinet_id, note_user_lang, note_en, uid_hash, status (`pending_review`) | relay |

**Vector index:** one single-field vector index on `kb_chunks.embedding` (flat, COSINE, dimension = EMBEDDING_DIM). **No Firestore pre-filters**: service-tag, cabinet and source-type filtering happens in Python after KNN (the corpus is small), so no composite vector indexes are needed.

**Diagnostic rules** (`data/seed/diag_rules.json`, loaded by ops-mock, never hard-coded): `optical_low_dbm` (−27), `optical_los_dbm` (−30), `wifi_congested_neighbours` (10), `dth_weak_signal_pct` (40). They must match the values written in the SOPs.

**Flags** (first match wins, decision 29):
- line: `los` if ont_status is `los` or optical_rx_dbm ≤ `optical_los_dbm`; `offline` if ont_status is `offline`; `low_power` if optical_rx_dbm < `optical_low_dbm`; else `ok`.
- wifi: `congested` if neighbours_on_channel > `wifi_congested_neighbours`; `weak_backhaul` if mesh_backhaul is `weak`; else `ok`.
- dth: `entitlement` if not entitlement_ok; `weak_signal` if signal_quality_pct < `dth_weak_signal_pct`; `stb_fault` if an stb_error remains; else `ok`.

**Remote-fix effects** (deterministic; then the service's `after.<action>` overrides from the seed are applied): `change_wifi_channel` → band + channel from params, neighbours_on_channel = 2; `set_wifi_band` → band from params, channel 36 (5 GHz) or 1 (2.4 GHz), neighbours_on_channel = 2; `reboot_ont` → `offline` becomes `online`, `los` stays (a fibre fault can't be fixed remotely); `resync_dth_entitlement` → entitlement_ok = true and an `E-16` error clears; `reprovision_ont` → `online` if optical_rx_dbm > `optical_los_dbm`. Action/service-type fit and Wi-Fi channels follow the §4 rules (422 otherwise).

## 2. Tool results (returned to Gemini as `FunctionResponse.response`)
Keep them small; every token adds latency.
```jsonc
// search_knowledge
{"results":[{"chunk_id":"SOP-FTTH-07#002","source_type":"sop","title":"SOP-FTTH-07 ONT LOS / no optical signal","lang":"en",
  "snippet":"<= 120 words","safety_critical":true}], "note":"none relevant" /* only if empty */}
// get_service
{"service_id":"SVC-88107","service_type":"ftth","plan":"Fibre 300","area":"Velachery","cabinet_id":"CAB-C14",
 "devices":[{"device_id":"ONT-88107","kind":"ont","model":"GPON dual-band ONT"}],"open_requests":0,
 // OPTIONAL, relay-added (decisions 41, 42), both omitted when empty (FTTH only; never for DTH):
 // up to RELATED_INCIDENTS_MAX dated chats/tickets whose cabinet tag equals cabinet_id exactly,
 // newest first, none older than RELATED_INCIDENTS_MAX_AGE_DAYS before the newest chat/ticket in the
 // corpus; search_knowledge item shape + "date"; also sent to the screen as a `citations` event.
 // Context, not a diagnosis: the note says so and the model decides whether one fits.
 "related_incidents":[{"chunk_id":"CHAT-20261118-NOC#001","source_type":"chat","title":"...","lang":"ta",
   "snippet":"<= 120 words","safety_critical":false,"date":"2026-11-18"}],
 "related_incidents_note":"Recent chats/tickets recorded on cabinet CAB-C14, newest first. Context only, not a confirmed cause: mention one only if it fits the symptom, with its date."}
// run_diagnostics
{"service_id":"SVC-88107","checked_at":"...","line":{"ont_status":"los","optical_rx_dbm":-31.2,"flag":"los"},
 "wifi":null,"dth":null,"summary_en":"No optical signal at the ONT (-31.2 dBm)"}
// check_van_stock
{"items":[{"part_no":"PATCH-SCAPC-3M","name":"SC/APC patch cord 3 m","qty":6,"location":"VAN-07","lead_time_days":0}]}
// get_open_requests
{"items":[{"sr_id":"SR-20412","status":"open","team":"fibre","service_id":null,"cabinet_id":"CAB-C14","summary_en":"..."}]}   // service_id null = a cabinet-wide SR
// propose_service_request / propose_remote_fix
{"confirmation_id":"ca_x1y2z3...","readback_text":"Raise a P1 SR to the fibre team for cabinet CAB-C14: splitter fault, 1 service down. Confirm?",
 "instruction":"Read this back in the user's language and wait for an explicit yes."}
// confirm_action (success, service request)
{"status":"committed","external_id":"SR-20418","say_id":"S R, two zero four one eight","url":"...","backend":"sheets"}
// say_id: the ID spelled for speech, one character at a time (decision 67); in the tool result and the
// action_result_note only, never stored or sent to the screen. duplicate_open_sr instructions carry it too.
// confirm_action (success, remote fix) — post_check is a fresh run_diagnostics done by the relay right after the fix
{"status":"committed","external_id":"RA-0007","say_id":"R A, zero zero zero seven","backend":"mock",
 "post_check":{"flag":"ok","summary_en":"Wi-Fi on 5 GHz channel 36, 2 neighbours"}}
// propose_* refused (validation or rate limit)
{"status":"refused","reason":"rate_limited|validation","detail":"unknown service SVC-99999","instruction":"Tell the user briefly and ask how to proceed."}
// confirm_action (refused by guard; the action stays pending). reason: same_turn (voice yes in the
// proposal's turn) | no_explicit_confirmation (no affirmation, or a negation heard) | already_decided
{"status":"refused","reason":"no_explicit_confirmation","instruction":"Read the summary back again and ask for a clear yes."}
// confirm_action: other outcomes (T12)
{"status":"cancelled","instruction":"Tell the user it is cancelled."}
{"status":"expired","instruction":"The confirmation expired; propose the action again if still needed."}
{"status":"checking","reason":"outcome_unknown","instruction":"The system is slow to confirm. Say you are checking with it. Don't ask for a new yes and don't say it is done; the result follows."}   // still pending; retries run with the same key (decisions 45, 47)
{"error":"not_found","instruction":"That confirmation is not known; propose the action again if needed."}   // unknown ID or another session's
{"error":"backend_unavailable","instruction":"Apologise briefly; the change was not confirmed. Offer to try again."}   // adapter write failed → stored status failed
// any tool error
{"error":"backend_unavailable","instruction":"Apologise briefly; the request is saved, offer to retry."}
```

## 3. Adapter interfaces
```python
class ServiceRequestAdapter(Protocol):
    backend: Literal["mock", "sheets"]
    async def create(self, req: ServiceRequestCreate, idempotency_key: str) -> ServiceRequestResult: ...
    async def list_open(self, service_id: str | None = None, cabinet_id: str | None = None) -> list[ServiceRequestSummary]: ...

class StockAdapter(Protocol):
    backend: Literal["mock", "sheets"]
    async def lookup(self, part_query: str, service_type: str | None = None) -> list[StockItem]: ...

class NetworkOpsAdapter(Protocol):
    backend: Literal["mock"]
    async def get_service(self, service_id: str) -> ServiceInfo: ...
    async def diagnose(self, service_id: str, scope: Literal["line", "wifi", "dth", "all"] = "all") -> Diagnostics: ...
    async def execute(self, service_id: str, req: RemoteActionCreate, idempotency_key: str) -> RemoteActionResult: ...  # service_id: decision 32

def get_service_request_adapter(settings) -> ServiceRequestAdapter   # by SR_BACKEND
def get_stock_adapter(settings) -> StockAdapter                      # by STOCK_BACKEND
def get_network_ops_adapter(settings) -> NetworkOpsAdapter           # by NETOPS_BACKEND (mock only)
```
Errors: raise `AdapterError(code: Literal["not_found","conflict","validation","unavailable"], message, uncertain: bool = False)`. `uncertain=True` when the backend may still have applied the request (a timeout, a dropped connection, a 5xx); every write implementation must set it in those cases (decision 45). Write calls carry `idempotency_key` and use `ADAPTER_WRITE_TIMEOUT_S`; one retry reuses the same key. The same contract test suite (`tests/adapters/contract.py`) runs against every implementation of an interface.

**Write methods** are `ServiceRequestAdapter.create` and `NetworkOpsAdapter.execute`. They are called **only** from `guard.confirm` (CLAUDE.md §8 rule 1). `get_service` and `diagnose` are reads.

**Google Sheets mapping (Phase 2 real backend):** one spreadsheet "Kural Field Ops", shared with the relay service account as Editor; auth via ADC / service account (no secrets). Two tabs:
- `ServiceRequests`: `sr_id | created_at | service_id | cabinet_id | team | priority | status | summary_en | summary_user_lang | parts | citations | created_by | source | idempotency_key | url`. Create = check the `idempotency_key` column for an existing row (return it if found), else append a row with `sr_id = SR-<20000 + n>` where `n` = number of **data** rows after appending (header excluded, so the first is SR-20001); `url` = sheet URL with `#gid=<tab gid>&range=A<row>`. `list_open` = rows with status `open` matching the service or cabinet.
- `VanStock`: `part_no | name | name_ta | qty | location | compatible_service_types | lead_time_days`. Lookup = case-insensitive match on part_no / name / name_ta, filtered by service type when given (cache 10 s).
- Remote fixes always go to the Network Ops API (mock): there is no real network to change.
- Row-level races are acceptable for the demo (single user); document this as a known limitation.

## 4. ConfirmationGuard (deterministic, no LLM)
`propose(session, turn, action_type, payload) -> PendingAction`
1. Validate the payload with pydantic, then the domain rules:
   - every `service_id` must exist in `services`; a `cabinet_id` must match a cabinet in `services`; a service request needs `service_id` **or** `cabinet_id`.
   - `create_service_request`: `team` and `priority` in their enums; every `parts[].part_no` exists in the stock catalogue.
   - `remote_fix`: the action must fit the service type (`reboot_ont`, `change_wifi_channel`, `set_wifi_band`, `reprovision_ont` → `ftth`; `resync_dth_entitlement` → `dth`); `change_wifi_channel` needs `band` and a `channel` allowed for it (2.4 GHz: 1, 6, 11; 5 GHz: 36, 40, 44, 48, 149, 153, 157, 161); `set_wifi_band` needs `band`.
   - `create_service_request` **duplicate rule** (decision 49): refuse with reason `duplicate_open_sr` (detail and instruction name the open SR) when an open SR with the same team exists for the same service, or a cabinet-wide open SR (no service) exists on the cabinet the new SR is about. Another service's SR on the same cabinet is not a duplicate.
2. If `writes_committed >= MAX_WRITES_PER_SESSION` → refuse with `rate_limited`.
3. Build `readback_text` **in code** from a template per action type and the validated payload (English, short; action, target, team, priority, band, channel). It is returned by `propose_*`, shown on the action card, and the model must say it **word for word** (decision 48). The `reprovision_ont` template always says "customer offline for about 2 minutes".
4. If an unexpired pending action of the session has the same type and payload, return it (decision 46). Otherwise store `pending_actions` with `status=pending`, `propose_turn=turn`, `expires_at=now+PENDING_ACTION_TTL_S`, and **cancel every other pending action of the session** (`action_update(status="cancelled", reason="superseded")`), so exactly one action is pending: the one on the card, the only one a confirmation can apply to (decision 48). Actions with a write in flight are not touched.
5. After the turn ends, the relay compares that turn's spoken text with each `readback_text` returned in it (`src/kural/relay/readback.py`: target IDs, priority, team, band, channel must be heard; no contradicting value; the team may be said in English or Tamil script, e.g. "fibre team" or "பைபர் டீமிற்கு", always followed by "team"/டீம; decision 54) and logs `readback check` (matched, missing, conflicts). T13 turns this into a metric.

`confirm(session, turn, confirmation_id, decision, latest_user_transcript, via="voice"|"ui") -> Outcome`. **Every** check must pass for `confirm`:
1. Pending action exists and `session_id` matches (otherwise outcome `not_found`). If expired → set status `expired`, outcome `expired`. If status is already `committed`/`cancelled`/`failed` → outcome `refused`, reason `already_decided` (no adapter call).
2. **Voice only:** `turn > propose_turn` (the spoken yes must come in a **later** user turn than the proposal). A UI tap (`via="ui"`) is an explicit act and may happen in the same turn, right after the read-back.
3. `via == "ui"` **or** `latest_user_transcript` passes the token check below.

**Token check (in `guard_tokens.py`):**
- Normalise: Unicode NFC, casefold, then **tokenise by splitting on whitespace and punctuation** (`re.split(r"[\s\.,!?;:'\"()\-]+")`). Do **not** use regex `\b`: it mis-splits Tamil words at vowel signs (e.g. `சரி`).
- Remove **neutral phrases** first (they contain a negation word but mean "go ahead"): `problem illa`, `problem illai`, `prachanai illa`, `parava illa`, `paravaillai`, `no problem`, `பிரச்சனை இல்ல`, `பிரச்சனை இல்லை`, `பரவாயில்ல`, `பரவாயில்லை` (matched on token sequences).
- **Affirmations:** `sari, seri, sariyaa, aamaa, aama, aamam, ok, okay, okey, confirm, confirmed, yes, yeah, podunga, podu, pannunga, pannu, done, go, correct, சரி, ஆமா, ஆமாம், ஓகே, பண்ணுங்க, போடுங்க, கரெக்ட், எஸ், யெஸ், யா, கன்ஃபார்ம், கன்பார்ம், கன்ஃபார்ம்ட், டன், ஓக்கே, பண்ணலாம்`.
- **Negations / hold:** `venam, vendam, vendaam, venaam, illa, illai, no, nope, wait, cancel, stop, hold, not, wrong, incorrect, வேண்டாம், வேணாம், இல்லை, இல்ல, நில்லு, தப்பு, தவறு, நோ, வெயிட், கேன்சல், ஸ்டாப், நாட், ராங், இன்கரெக்ட்`. (Decision 61 added the Tamil-script spellings speech recognition gives for English yes/no words, e.g. "எஸ். கன்ஃபார்ம்.", "நோ, வெயிட்". Decision 54 added `correct`/`கரெக்ட்` and, so that "not correct" / "கரெக்ட் இல்ல" / "wrong" still refuse, `not, wrong, incorrect, தப்பு, தவறு`.)
- Pass = at least one affirmation token **and** no negation token remaining after neutral phrases are removed.

**Turn and transcript rules:** a user turn starts with the first input transcription after a `turn_complete`, **or** with a typed `text` message. `latest_user_transcript` = the final input transcription of the current turn, or the typed text.
4. Re-validate the payload, then call the adapter with `idempotency_key = confirmation_id`: `ServiceRequestAdapter.create` for `create_service_request`, `NetworkOpsAdapter.execute` for `remote_fix`.
5. **Remote fix only:** right after a successful `execute`, call `NetworkOpsAdapter.diagnose(service_id, scope)` (scope from the action: wifi actions → `wifi`, ONT actions → `line`, DTH → `dth`) and store the result as `post_check`. This is deterministic verification in code; the model only reports it.
6. Set status `committed` (with external_id, url, backend, post_check) or `failed` (a definite error: `AdapterError` with `uncertain=False`, e.g. 4xx, or the backend reports the action failed); increment `writes_committed` **only on committed**; emit `action_update`.
   - **Outcome unknown** (decisions 45, 47): an `AdapterError` with `uncertain=True`, or a timeout. The backend may have done it, so the guard **retries once at once with the same `confirmation_id`** (idempotency key). If that is uncertain too, the status **stays `pending`**, `expires_at` restarts (now + TTL), the outcome is `checking`, `action_update(status="pending", reason="checking")` is emitted, and the relay **re-checks** in the background with the same key (`WRITE_RECHECK_S`, `WRITE_RECHECKS` times). The final result is emitted and sent to the model as a note (`prompts/action_result_note_v1.md`); if every re-check is uncertain, it stays pending with reason `outcome_unknown` and the model asks whether to try again (a yes retries with the same key). While a write or re-check runs, further confirms or taps return `checking` and start nothing, and `expire_stale` skips it. If the backend is slower than `WRITE_TOOL_TIMEOUT_S - 2`, the model gets `checking` and the outcome follows as a note. **Success is reported only when the backend confirms.**
- `decision == "cancel"` → status `cancelled` (no transcript check needed).
- Any failed check → **stored status unchanged** (still `pending`), `refusals += 1`, outcome `refused` with a reason, emit `action_update(status="refused")` (an event, not a stored status). The model is told to read back again.
- `propose` refusals return the propose-refused shape in §2 and store nothing.
- **Actor identity:** the relay fills `created_by` with `user-<uid_hash>` where `uid_hash = sha256(uid)[:12]`. The raw Firebase uid is never stored or sent to backends.
- Token lists live in `src/kural/relay/guard_tokens.py` and are unit-tested. The eval logs and reviews false accepts and false rejects.

## 5. Corpus document format (`data/corpus/**.md`)
```markdown
---
doc_id: SOP-FTTH-07
source_type: sop            # sop | manual | ticket | chat | wiki
title: "SOP-FTTH-07 ONT LOS / no optical signal"
lang: en                    # en | ta | mixed
service_tags: [ftth]        # ftth | wifi | dth
cabinet_ids: []             # street cabinets the doc is about, e.g. [CAB-C14]
uri: "kb://sop/SOP-FTTH-07"
scenario_ids: [S01]
reviewed_by: ""             # human initials once reviewed
---
## 1. Safety
...
```
Chats use one message per line: `[2026-11-18 22:10] Karthik (NOC night): C-14 cabinet la splitter alarm, 9 customers LOS…`

## 6. Language tag (deterministic, relay-side)
Used for the `lang` field on final transcripts and for `turns.lang_detected`. No LLM.
- `ta`: ≥ 50% of letters are Tamil script (U+0B80–U+0BFF).
- `tanglish`: some Tamil script mixed with Latin, **or** Latin-only text containing ≥ 1 token from a small romanised-Tamil list (`romba, enna, irukka, irukku, aaguthu, pannanum, pannunga, podunga, sari, seri, illa, venam, konjam, epdi, enga, inga, theriyuma, sollunga, aamaa, varudhu, maathu`), kept in `src/kural/relay/lang_tag.py`.
- `en`: otherwise. Empty text → `null`.
