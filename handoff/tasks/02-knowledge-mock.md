# Day 1 evening – Day 2 (Mon 23 – Tue 24 Nov): knowledge, retrieval, mock systems

---
## T04 · D-1 · Corpus + seed generator

**Context:** `data/spec/scenarios.yaml` (human-written, 20 scenarios; format in `scenarios.example.yaml`) and `handoff/mock-data-spec.md` define the fictional Thendral Connect field-service knowledge. Prompt: `prompts/corpus_generator_v2.md`.

**Goal:** `uv run python -m kural.ingest.generate --spec data/spec/scenarios.yaml --out data/corpus` writes all corpus docs, and `--seed` writes `data/seed/services.json`, `line_state.json`, `van_stock.json` and `diag_rules.json`.

**Files:** `src/kural/ingest/generate.py`, `src/kural/ingest/seed_data.py` (services, line state, van stock, diag rules: generate **deterministically in Python** from the spec in mock-data-spec.md §1–4, with the scenario services set up as the scenarios need; no LLM needed), `tests/ingest/test_generate.py`.

**Behaviour:** for each scenario, call `GENERATOR_MODEL_ID` (google-genai, `vertexai=True`, JSON response) with the prompt filled in; validate the output (front matter keys, `doc_id` unique, `source_type` valid, every `must_contain` fact present, checked loosely by keywords); retry once on failure; write files; add distractor tickets and chats (mock-data-spec §3 counts) in a second pass. `--only S01,S02` and `--dry-run` flags. Never overwrite a file whose front matter has a non-empty `reviewed_by`.

**Acceptance:** about 150 docs written; validation report printed; reviewed files preserved on re-run.

**Tests:** front-matter validator; must_contain checker; reviewed-file protection (no live calls; mock the client).

**Do not:** use real company or person names; skip validation.

---
## T05 · D-3 · Ingest job: chunk → enrich → embed → Firestore

**Context:** Corpus format in `contracts/data-models.md §5`; collection specs in §1; enricher prompt `prompts/chunk_enricher_v2.md`.

**Goal:** `uv run python -m kural.ingest.run --corpus data/corpus [--rebuild]` fills `kb_docs` and `kb_chunks` (with vectors) and prints stats. It also runs as a Cloud Run Job (same entrypoint).

**Files:** `src/kural/ingest/run.py`, `chunkers.py`, `enrich.py`, `embed.py`, `scripts/create_vector_index.sh`, tests in `tests/ingest/`.

**Chunking rules:** sop/manual/wiki: split on `##` headers, max ~450 tokens (approximate as words × 1.3), 50-token overlap; ticket: whole ticket; chat: groups of 5–10 messages per shift, never splitting a message. `chunk_id = {doc_id}#{n:03d}`.

**Enrich:** `ENRICH_MODEL_ID`, JSON mode, concurrency 8, retry with backoff. **Embed:** `EMBEDDING_MODEL_ID`, `output_dimensionality=EMBEDDING_DIM`, task type for documents (`RETRIEVAL_DOCUMENT`, check the name), text = `title + "\n" + text + "\n" + summary_en`, batched. Store with `Vector(...)`. Idempotent: skip unchanged chunks (hash of text + model id).

`scripts/create_vector_index.sh` (plus a `.ps1` twin or a Python equivalent for Windows): `gcloud firestore indexes composite create` for the `kb_chunks` vector field `embedding` only (flat, COSINE, dimension from env; no extra fields, because filtering is done in Python, see T06). Check the exact flags in the current docs.

**Acceptance:** all chunks stored with embeddings; re-run skips unchanged; the index command documented and working.

**Tests:** chunkers (header split, overlap, chat grouping); hash-skip logic; enrich JSON parsing (mocked client).

**Do not:** embed in the request path of the relay; store vectors anywhere other than Firestore.

---
## T06 · D-4 · Retriever: dual query, KNN, RRF, diversity

**Context:** The relay's `search_knowledge` tool needs this. It must return in under 300 ms p50.

**Goal:** `async def search(query_original, query_en, service_id=None, source_types=None, top_k=RETRIEVAL_TOP_K) -> SearchResult` in `src/kural/relay/retriever.py`.

**Algorithm**
1. **One** embedding call with both strings (task type for queries, `RETRIEVAL_QUERY`; check the name), skipping `query_en` if it equals `query_original`.
2. Two **unfiltered** Firestore `find_nearest` calls in parallel (`limit=20`, COSINE, `distance_result_field`). Convert distance to similarity (`1 − distance`) and **drop hits below `RETRIEVAL_MIN_SCORE` in each list before merging**.
3. Python-side filtering: if `source_types` given, keep only those types; if `service_id` given, look up its service type and cabinet (cached `services` read) and **boost** (don't exclude) chunks whose `service_tags` match (`ftth` services match `ftth` and `wifi`; `dth` matches `dth`) or whose `cabinet_ids` contain its cabinet (move them ahead by one RRF rank-equivalent each). Then Reciprocal Rank Fusion (k=60) across both lists.
4. Diversity: at most 2 chunks per `source_type`; always keep a `safety_critical` chunk if one is in the top 8.
5. Trim each snippet to ≤ 120 words; return `results` (contract in data-models §2) plus timings `{embed_ms, knn_ms, total_ms}`.

**Files:** `src/kural/relay/retriever.py`, `src/kural/relay/embedder.py`, `tests/relay/test_retriever.py`.

**Store abstraction:** put Firestore access behind a small `VectorStore` protocol (`async knn(vector, limit) -> list[Hit]`) so unit tests use `FakeVectorStore`. Don't rely on the Firestore emulator for `find_nearest` (support is uncertain); vector search is covered by the `live` test against real Firestore.

**Acceptance:** unit tests pass with fake embedder and fake store; a live smoke test (`pytest -m live`) returns SOP-FTTH-07 and the CAB-C14 NOC chat for the hero Tanglish query.

**Tests:** RRF ordering, min-score drop before merge, service-tag and cabinet boost, source-type filter, diversity cap, safety keep, trimming.

**Do not:** call an LLM in the retriever.

---
## T07 · D-5 · Retrieval eval (Recall@5)

**Context:** `data/eval/gold_queries.jsonl` (format in mock-data-spec §5). Humans write the gold labels; you build the harness, and may draft candidate queries for human editing.

**Goal:** `uv run python -m kural.eval.recall --gold data/eval/gold_queries.jsonl [--use-ref-en]` prints Recall@5 overall and by direction (ta→en, tanglish→en, en→ta, mixed), p50/p95 retrieval latency, and failures (query, expected, got). Appends a summary section to `docs/eval-report.md` (replacing the previous summary between markers `<!-- recall:start -->` / `<!-- recall:end -->`).

- `--use-ref-en`: uses `query_en_ref` as `query_en` (simulates the Live model's rewrite). Without it, run original-only to show the benefit of the dual query: **report both** (good evidence for the docs and LinkedIn post).

**Files:** `src/kural/eval/recall.py`, `tests/eval/test_recall.py`, `scripts/draft_gold_queries.py` (optional helper).

**Acceptance:** report prints; markers updated; both modes compared.

**Do not:** tune the gold set to fit the results.

---
## T08 · A-1 · ops-mock service (field-ops systems)

**Context:** `contracts/ops-mock.openapi.yaml` is the spec. Firestore collections `services`, `mock_line_state`, `mock_van_stock`, `mock_service_requests`, `mock_remote_actions`, `mock_idempotency`; rules in `data/seed/diag_rules.json`.

**Goal:** a FastAPI app at `kural.ops_mock.main:app` that implements the OpenAPI spec exactly, plus `scripts/seed.py` to load `data/seed/*.json`.

**Details:** SR IDs `SR-20001…` and remote-action IDs `RA-0001…` from Firestore transaction counters; `Idempotency-Key` header required on POSTs (same key → same response with 200); diagnostics flag values with `diag_rules.json` and build a one-line `summary_en`; remote fixes validate action vs service type and the allowed channels (422 otherwise) and **mutate `mock_line_state` deterministically** (effects in mock-data-spec §2) so a following diagnostics call shows the result; `open_requests` on a service counts open SRs for it; van-stock search: case-insensitive match on part_no / name / name_ta, filter by service type, max 5; SR `url` = `${OPS_MOCK_PUBLIC_URL}/ui/service-requests/{sr_id}`, plus **tiny read-only HTML pages** at `/ui/service-requests`, `/ui/service-requests/{sr_id}` and `/ui/services/{service_id}` (shows line state before/after a fix; useful in the demo video). `Dockerfile.ops_mock`.

**Files:** `src/kural/ops_mock/{main.py,routes.py,store.py,diagnostics.py,ui.py}`, `scripts/seed.py`, `Dockerfile.ops_mock`, `tests/ops_mock/test_api.py` (Firestore emulator).

Register the `/ui/*` HTML routes with `include_in_schema=False`: they are demo helpers, not part of the API contract.

**Acceptance:** all API endpoints match OpenAPI (a test compares FastAPI's generated `openapi.json` paths and methods to the contract file; `/ui/*` routes are excluded so the test stays exact); idempotency tested; S02 flow tested (diagnostics congested → `change_wifi_channel` 5 GHz/36 → diagnostics ok); `reboot_ont` does not clear a LOS.

**Do not:** add auth code inside the app (Cloud Run IAM handles it); add API endpoints not in the contract (the `/ui/*` helpers are the only exception); store customer names, phone numbers or addresses.

---
## T09 · A-2 · Adapter interfaces + MockAdapter + contract test suite

**Context:** `contracts/data-models.md §3`. The relay must never know which backend it's using.

**Goal:** `src/kural/relay/adapters/{base.py,mock.py,factory.py}` and a reusable contract suite `tests/adapters/contract.py` that later runs against the Google Sheets adapters too.

**Details:** `MockServiceRequestAdapter` / `MockStockAdapter` / `MockNetworkOpsAdapter` call ops-mock over `httpx.AsyncClient` with a Google ID token for the audience `OPS_MOCK_URL` (use `google.oauth2.id_token.fetch_id_token`; skip when the URL is localhost); 3 s timeout; one retry on 5xx or timeout; map HTTP errors to `AdapterError` codes. Factory picks by `SR_BACKEND` / `STOCK_BACKEND` / `NETOPS_BACKEND`.

**Contract suite (parametrised fixture `adapter`):** *ServiceRequestAdapter:* create SR → returns id + url; same idempotency key → same id; unknown service → `validation`; neither service_id nor cabinet_id → `validation`; list_open by service and by cabinet includes the new SR. *StockAdapter:* lookup "patch cord" finds the part; service-type filter works; qty 0 rows are returned with lead time. *NetworkOpsAdapter (mock only):* get_service unknown → `not_found`; diagnose returns flags; execute is idempotent; wrong action for the service type → `validation`.

**Acceptance:** contract suite green against the mock running on the emulator.

**Do not:** let any code outside `adapters/` import httpx for these backends.
