# Prompt Log

How prompts evolved: runtime prompts (`/prompts`) and Claude Code task prompts (`/handoff/tasks`). Claude Code appends an entry after every task (see CLAUDE.md §10). Stage 7 uses this file to build the Prompt Evolution log.

## Format
```
### <YYYY-MM-DD HH:MM IST> · <Task ID> · <short title>
- Prompt given (excerpt, max 10 lines):
- What I (Claude Code) did:
- Key decisions + why:
- Changed vs previous version:
- Measured effect:
- Human review needed on:
```

## Key prompts to track (v1 → final)
| Prompt | File | v1 date | Current | What to measure |
|---|---|---|---|---|
| Live system instruction | prompts/live_system_v*.md | 2026-11-25 | v1 | language match, grounded %, unconfirmed writes, avg reply length |
| `search_knowledge` tool description | contracts/tools.json | 2026-11-23 | v1 | query_en quality, Recall@5 |
| Corpus generator | prompts/corpus_generator_v*.md | 2026-11-23 | v1 | review edits per file, Tamil naturalness |
| Chunk enricher | prompts/chunk_enricher_v*.md | 2026-11-24 | v1 | Recall@5 for English queries on Tamil chunks |
| Eval judge | prompts/eval_judge_v*.md | 2026-11-27 | v1 | agreement with human spot-checks |

---

## Entries

### 2026-11-22 · Stages 1–6 · Design with Claude (coach)
- Prompt given (excerpt): project instructions "Principal GenAI Solution Architect … work in stages and stop at each gate".
- What happened: requirements (33 rows incl. SE-1..8), Baseline v1 (Tamil/Tanglish + English, manufacturing maintenance), Option B scored 31/35, architecture, 7-day plan, this handoff package.
- Key decisions: Cloud Run relay holds the Live session; deterministic confirmation guard; dual-query retrieval; Day-1 gate.
- Human decisions: judging criteria, 1-week scope, mock→real backend, recorded demo, Tamil + English, approved Option B.
