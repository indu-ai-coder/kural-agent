# Day 0 (Sun 22 Nov): task prompts

Paste each `---`-separated prompt into a **fresh Claude Code session at the repo root**. CLAUDE.md loads automatically.

---
## T00 · S-3 · Python/web project skeleton + CI

**Context:** Kural repo scaffold exists (CLAUDE.md, contracts/, prompts/, docs/, handoff/, empty src/ folders). Nothing is runnable yet. Stack: CLAUDE.md §3.

**Goal:** A runnable, lint-clean, tested skeleton that every later task builds on.

**Files to create / modify**
- `pyproject.toml`: package `kural` (src layout), Python 3.12, deps from CLAUDE.md §3 (no Sheets client yet), dev deps pytest, pytest-asyncio, ruff. Ruff config: line-length 100, select E,F,I,UP,B,ASYNC.
- `src/kural/__init__.py`, and `__init__.py` in each subpackage (remove the `.gitkeep`s).
- `src/kural/shared/config.py`: `Settings(BaseSettings)` with every env var in the root `.env.example` (typed, defaults as in the file), `model_config = SettingsConfigDict(env_file='.env', extra='ignore')` so unknown keys never break loading; **no** `VITE_*` vars (they belong to `web/.env`); `get_settings()` cached.
- `src/kural/shared/logging.py`: JSON logger `get_logger(name)` with `bind(session_id=..., turn=...)` support (a contextvars-based adapter is fine).
- `src/kural/shared/prompts.py`: `load(name: str, version: str | None = None) -> str` reads `prompts/{name}_{version}.md` (version defaults to the highest vN), strips the leading HTML comment.
- `src/kural/shared/models.py`: pydantic models for **all** of `contracts/data-models.md` §1–2 and the OpenAPI schemas (Service, Device, Diagnostics, RemoteActionCreate, RemoteAction, StockItem, ServiceRequestCreate, ServiceRequest, PendingAction, KbChunk, TurnMetrics, tool-result models) plus WS message models for every `$defs` entry in `contracts/ws-protocol.schema.json` (discriminated union on `type`).
- `src/kural/shared/firestore.py`: `get_db()` returns an `AsyncClient` (honours `FIRESTORE_EMULATOR_HOST`, `FIRESTORE_DATABASE`).
- `tests/shared/test_config.py`, `test_prompts.py`, `test_models.py`.
- `web/`: Vite + TypeScript (strict) project, `npm run dev|build|lint|test` (eslint + vitest); `src/main.ts` placeholder.
- `.github/workflows/ci.yml`: uv sync, ruff check, ruff format --check, pytest (no live tests); web: npm ci, lint, test, build.
- `scripts/mix_noise.sh`: `mix_noise.sh <clean.wav> <noise.wav> <snr_db> <out.wav>` with ffmpeg (resample to 16 kHz mono).

**Interfaces/contracts:** models must match `contracts/` field-for-field. Write a test that loads `contracts/ws-protocol.schema.json` and checks every `$defs` key has a model.

**Acceptance criteria**
- `uv sync && uv run pytest -q` passes; `uv run ruff check .` is clean.
- `(cd web && npm ci && npm run lint && npm test && npm run build)` passes.
- `prompts.load("live_system")` returns the highest version (currently v2) without the HTML comment.
- CI workflow is valid YAML and runs the same commands.

**Tests to write:** config defaults + env override; prompt loader picks the highest version (v2 over v1); model round-trip for ServiceRequestCreate / RemoteActionCreate / PendingAction / each WS message type; contract-coverage test above.

**Do not:** implement relay or business logic; add frameworks; hard-code project IDs.
