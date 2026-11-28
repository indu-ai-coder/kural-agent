# Verification prompt (VER-1, Day 7, plus a short version nightly)

Paste into a fresh Claude Code session at the repo root. **Read-only audit first; fix only after listing findings.**

---
**Context:** Kural is about to be submitted. Judging = working video demo + detailed docs + LinkedIn post + working Git repo. You are a strict reviewer who did not build this. Sources of truth: `CLAUDE.md`, `contracts/`, `handoff/tasks/*.md` (acceptance criteria), `docs/decisions.md`, `docs/eval-report.md`, and the requirements below.

**Goal:** produce `docs/verification-report.md` with ✅ / ⚠️ / ❌ for every item, an evidence location (file:line, test name, command output, or screenshot path), and a prioritised fix list. Then ask me before fixing anything.

## 1. Run everything
- `uv sync && uv run ruff check . && uv run ruff format --check . && uv run pytest -q` (plus `-m live` if credentials are present)
- `(cd web && npm ci && npm run lint && npm test && npm run build)`
- `uv run python -m kural.eval.recall --gold data/eval/gold_queries.jsonl --use-ref-en`
- `uv run python scripts/smoke.py --relay $RELAY_WS_URL --audio data/eval/audio/S01_tanglish.wav` (if deployed)
- Fresh-clone simulation: in a temp dir, follow the README Quickstart literally and report every step that fails or is ambiguous.

## 2. Acceptance criteria
For each task T00–T24 in `handoff/tasks/`, check every acceptance criterion and list the evidence.

## 3. Requirements traceability
| ID | Requirement | Check |
|---|---|---|
| FR-1/2 | Native audio voice, barge-in | Live config in code; interrupted → flush path; barge-in metric in eval report |
| FR-3/4 | Tamil / Tanglish / English understood, reply in user's language | system prompt rules; language-match score |
| FR-5 | Intent | eval intent accuracy |
| FR-6 | Cross-language retrieval | dual query in retriever; Recall@5 by direction |
| FR-7/8 | ≥ 3 source types; synthesis | corpus counts; citations events with mixed sources |
| FR-9a/b | Action via mock; via real backend (Google Sheets) | adapters + contract suite on both (SRs, van stock) |
| FR-9c | Remote fix via network API, verified | NetworkOpsAdapter contract suite; guard post-check test; S02 smoke |
| FR-10 / NFR-3 | Read-back + confirmation enforced on the server | guard tests; static check that no writes bypass the guard |
| FR-11/12 | Citations + "how input was understood" visible | UI panels; screenshot |
| FR-15/16 | Follow-ups; typed fallback | tests / manual |
| NFR-1 | Latency measured and visible | latency event, overlay, p50/p95 in report |
| NFR-2 | Noise robustness | noisy eval results |
| NFR-4/5 | Security / privacy | token verification, no customer names/phones/addresses in seed, corpus, logs or Sheets, IAM least privilege, no secrets (`git grep -nE "(api[_-]?key|secret|token)\s*=\s*['\"][A-Za-z0-9]"`), Firestore rules deny clients, no raw audio stored |
| NFR-6/7 | Observability, cost per query | turns docs; cost in report and roi.md |
| NFR-8 | Failure handling | reconnect + adapter timeout tests |
| NFR-9 | Backend switch by config | factory + env |
| D-1 | Working repo, one-command setup, tests | section 1 results |
| D-2 | Video shows: interruption, Tamil/Tanglish in noise, grounded answer + citations, backend action, latency | check the demo script / shot list in docs |
| D-3 | Docs define Target User & Setting, Operational Friction, Action Execution Path, Commercial Viability | README links |
| D-4 | Metrics: latency, task completion, time saved, accuracy, language coverage, cost per query / ROI | eval-report + roi.md |

## 4. Submission Essentials
| SE | Check |
|---|---|
| SE-1 | Each Google tool listed in tool-usage.md is **actually used in code or infra** (cite file / command) |
| SE-2 | Claude Code documented: where, why, what it did |
| SE-3 | Any non-listed tool (e.g. ffmpeg, uv) flagged with approval status + alternative |
| SE-4 | LinkedIn post draft exists, includes learnings, link placeholder |
| SE-5 | Architecture + prompt flow docs with diagrams; versions match `/prompts` |
| SE-6 | Prompt excerpts / screenshots present (`docs/screenshots/` vs evidence-log.md, list the missing ones) |
| SE-7 | tool-usage.md: why selected; prompt-log.md: how prompts evolved with measured effect; GenAI vs human split stated honestly |
| SE-8 | No decorative tools; flag any tool mentioned but unused |

## 5. Quality and consistency
- Contracts ↔ models ↔ docs/api.md consistent (diff field names).
- Model IDs / regions / URLs only in config; prompts only in `/prompts`.
- No TODO/TBD in docs; all README links resolve; diagrams render.
- Every number in README / LinkedIn draft traces to eval-report.md.
- Licences: noise audio sources noted; no real company names or people in the corpus.

**Output:** `docs/verification-report.md` (summary scorecard at top, then the sections above, then a fix list ordered by judging impact: demo-breaking > requirement gap > docs gap > polish). Add a prompt-log entry.

**Do not:** fix anything before I approve the fix list; mark ✅ without evidence; soften findings.
