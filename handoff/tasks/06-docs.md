# Day 6 (Sat 28 Nov): documentation (judged deliverable)

---
## T24 · DOC-1 · Finish the judge-facing docs from as-built facts

**Context:** The code is frozen (tag v1.0.x). Judges read the README first, then `/docs`. Everything must be **accurate to the code and measured results**. No claims that aren't backed by `docs/eval-report.md`, the code, or a cited source.

**Goal:** finish these files:
1. `README.md`: every section listed in its stub. Quickstart must work on a fresh clone (a human tests this on Day 7). Embed a screenshot of the UI and the architecture diagram. Put the headline metrics table near the top.
2. `docs/architecture.md`: update to as-built: final model ID and region, component table, the **action execution path**, non-functionals with **measured** latency (replace estimates), failure modes as implemented, known limitations (e.g. Sheets race, 2.5 model retirement 13 Dec 2026 and the migration plan).
3. `docs/prompt-flow.md`: make sure every LLM call in the code appears; versions match the files in `/prompts`.
4. `docs/tool-usage.md`: fill "What it did" for each tool **from the code and logs**; remove tools that weren't actually used (e.g. Antigravity, if it wasn't).
5. `docs/roi.md`: replace the estimate with measured cost per resolved query from eval; keep assumptions explicit.
6. `docs/api.md`: matches the code (WS messages, close codes, tools).
7. `docs/prompt-log.md`: add a "Prompt evolution highlights" section at the top: 3–5 prompts, v1 → final, with what changed, why, and the measured effect (short excerpts only).
8. Render Mermaid diagrams to PNG into `docs/screenshots/` (use `@mermaid-js/mermaid-cli` via npx; if unavailable, leave Mermaid source, which GitHub renders).

**Acceptance:** every number in the README traces to eval-report.md; every link works; `grep -ri "TODO\|TBD" docs README.md` returns nothing; a reader can reach Target User & Setting, Operational Friction, Action Execution Path and Commercial Viability from the README in one click each.

**Do not:** overstate the GenAI or human contributions; invent metrics; include secrets or real personal data in screenshots.
