# Data Models and Internal Contracts

Implement these as pydantic v2 models in `src/kural/shared/models.py` and Python Protocols in `src/kural/relay/adapters/base.py`. This file is the spec.

## 1. Firestore collections

| Collection | Doc ID | Fields | Written by |
|---|---|---|---|
| `kb_docs` | `doc_id` | source_type, title, lang, uri, asset_ids[], updated_at | ingest |
| `kb_chunks` | `chunk_id` = `{doc_id}#{n:03d}` | doc_id, source_type (`sop\|manual\|ticket\|chat\|wiki`), title, lang (`en\|ta\|mixed`), text, summary_en, asset_ids[], safety_critical (bool), uri, **embedding: Vector(EMBEDDING_DIM)**, updated_at | ingest |
| `assets` | `asset_id` | name, line, plant, aliases{en[], ta[]} | seed |
| `mock_inventory` | `part_no` | name, name_ta, qty, bin, plant, compatible_assets[], lead_time_days | seed / mock |
| `mock_work_orders` | `wo_id` | WorkOrder (see OpenAPI) + idempotency_key | mock |
| `mock_reservations` | `reservation_id` | Reservation + idempotency_key | mock |
| `mock_idempotency` | key | response_json, created_at | mock |
| `pending_actions` | `confirmation_id` (`ca_` + 12 chars) | session_id, uid, action_type (`create_work_order\|reserve_part`), payload, readback_text, propose_turn (int), status (`pending\|committed\|cancelled\|expired\|refused\|failed`), expires_at, external_id, url, backend, created_at, decided_at, decided_via (`voice\|ui`) | relay guard |
| `sessions` | `session_id` | uid_hash, model_id, started_at, ended_at, turns, writes_committed, resume_handle, lang_counts{} | relay |
| `turns` | `{session_id}_{turn:04d}` | turn_id, lang_detected, transcript_in, transcript_out (only if STORE_TRANSCRIPTS), tools[{name, ms, status}], citations[chunk_id], ttfa_ms, hops{...}, grounded, usage{input_audio_tokens, output_audio_tokens, input_text_tokens, output_text_tokens}, cost_est_usd | relay metrics |
| `field_notes` *(stretch)* | auto | asset_id, note_user_lang, note_en, uid_hash, status (`pending_review`) | relay |

**Vector index:** `kb_chunks.embedding`, flat, distance COSINE, dimension = EMBEDDING_DIM. Optional composite pre-filter on `asset_ids` (array-contains) and `source_type`.

## 2. Tool results (returned to Gemini as `FunctionResponse.response`)
Keep them small; every token adds latency.
```jsonc
// search_knowledge
{"results":[{"chunk_id":"SOP-M12#003","source_type":"sop","title":"SOP-M12 Motor overheating","lang":"en",
  "snippet":"<= 120 words","safety_critical":true}], "note":"none relevant" /* only if empty */}
// check_inventory
{"items":[{"part_no":"6205-2RS","name":"Deep groove ball bearing","qty":4,"bin":"B-12","lead_time_days":3}]}
// get_open_work_orders
{"items":[{"wo_id":"WO-1031","status":"open","summary_en":"..."}]}
// propose_work_order / propose_part_reservation
{"confirmation_id":"ca_x1y2z3...","readback_text":"Create P2 work order for L3-CONV-M1: drive motor overheating, replace bearing 6205-2RS x1. Confirm?",
 "instruction":"Read this back in the user's language and wait for an explicit yes."}
// confirm_action (success)
{"status":"committed","external_id":"WO-1042","url":"...","backend":"mock"}
// confirm_action (refused by guard)
{"status":"refused","reason":"no_explicit_confirmation","instruction":"Read the summary back again and ask for a clear yes."}
// any tool error
{"error":"backend_unavailable","instruction":"Apologise briefly; the request is saved, offer to retry."}
```

## 3. Adapter interfaces
```python
class WorkOrderAdapter(Protocol):
    backend: Literal["mock", "sheets"]
    async def create(self, req: WorkOrderCreate, idempotency_key: str) -> WorkOrderResult: ...
    async def list_open(self, asset_id: str) -> list[WorkOrderSummary]: ...

class InventoryAdapter(Protocol):
    backend: Literal["mock", "sheets"]
    async def lookup(self, part_query: str, asset_id: str | None, plant: str = "CHN-1") -> list[InventoryItem]: ...
    async def reserve(self, req: ReservationCreate, idempotency_key: str) -> ReservationResult: ...

def get_work_order_adapter(settings) -> WorkOrderAdapter   # by ACTION_BACKEND
def get_inventory_adapter(settings) -> InventoryAdapter    # by INVENTORY_BACKEND
```
Errors: raise `AdapterError(code: Literal["not_found","conflict","validation","unavailable"], message)`. Same contract test suite (`tests/adapters/contract.py`) runs against every implementation.

**Google Sheets mapping (Phase 2 real backend):** one spreadsheet "Kural Plant Systems", shared with the relay service account as Editor; auth via ADC / service account (no secrets). Three tabs:
- `WorkOrders`: `wo_id | created_at | asset_id | priority | status | summary_en | summary_user_lang | parts | citations | created_by | source | idempotency_key | url`. Create = check `idempotency_key` column for an existing row (return it if found), else append a row with `wo_id = WO-<1000 + row number>`; `url` = sheet URL with `#gid=<tab gid>&range=A<row>`. `list_open` = rows with status `open` for the asset.
- `Inventory`: `part_no | name | name_ta | qty | bin | plant | compatible_assets | lead_time_days`. Lookup = case-insensitive match on part_no / name / name_ta (cache 10 s).
- `Reservations`: `reservation_id | created_at | part_no | qty | wo_id | requested_by | idempotency_key`. Reserve = idempotency check → read qty → `conflict` if insufficient → write qty − n → append row.
- Row-level races are acceptable for the demo (single user); document this as a known limitation.

## 4. ConfirmationGuard (deterministic, no LLM)
`propose(session, turn, action_type, payload) -> PendingAction`
1. Validate the payload with pydantic. `asset_id` must exist in `assets`; `part_no` must exist for reservations; priority must be in the enum.
2. If `writes_committed >= MAX_WRITES_PER_SESSION` → refuse with `rate_limited`.
3. Build `readback_text` from a **template** (English, short); the model reads it out in the user's language.
4. Store `pending_actions` with `status=pending`, `propose_turn=turn`, `expires_at=now+PENDING_ACTION_TTL_S`.

`confirm(session, turn, confirmation_id, decision, latest_user_transcript, via="voice"|"ui") -> Outcome`. **Every** check must pass for `confirm`:
1. Pending action exists, `session_id` matches, `status == pending`, not expired (otherwise `expired`/`not_found`).
2. `turn > propose_turn` (the confirmation is in a **later** user turn).
3. `via == "ui"` **or** `latest_user_transcript` contains an affirmation token, matched case-insensitively and Unicode-normalised on token boundaries, with **no** negation token in the same transcript.
   - Affirmations: `sari, seri, aamaa, aama, ok, okay, confirm, yes, podunga, pannunga, done, சரி, ஆமா, ஆமாம், பண்ணுங்க, போடுங்க`
   - Negations / hold: `venam, vendam, illa, no, wait, cancel, stop, வேண்டாம், இல்லை, இல்ல`
4. Re-validate the payload, then call the adapter with `idempotency_key = confirmation_id`.
5. Set status `committed` (with external_id, url, backend) or `failed`; increment `writes_committed`; emit `action_update`.
- `decision == "cancel"` → status `cancelled` (no transcript check needed).
- Any failed check → status unchanged, outcome `refused` with a reason, emit `action_update(status="refused")`. The model is told to read back again.
- Token lists live in `src/kural/relay/guard_tokens.py` and are unit-tested. The eval logs and reviews false accepts and false rejects.

## 5. Corpus document format (`data/corpus/**.md`)
```markdown
---
doc_id: SOP-M12
source_type: sop            # sop | manual | ticket | chat | wiki
title: "SOP-M12 Conveyor drive motor overheating"
lang: en                    # en | ta | mixed
asset_ids: [L3-CONV-M1, L2-CONV-M1]
uri: "kb://sop/SOP-M12"
scenario_ids: [S01]
reviewed_by: ""             # human initials once reviewed
---
## 1. Safety
...
```
Chats use one message per line: `[2026-11-18 22:10] Murugan (night shift): L3 conveyor motor sound jaasthi, grease leak irukku…`
