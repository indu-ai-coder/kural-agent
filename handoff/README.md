# Handoff: Claude Code build order

> **Current schedule: [PLAN-4DAY.md](PLAN-4DAY.md)** (compressed 4-day tracker with scope cuts). The dates below are from the original 7-day plan.

Paste one task at a time into a **fresh Claude Code session at the repo root** (CLAUDE.md loads automatically). Each task ends with tests passing, a prompt-log entry and a commit.

| Day | Task | Plan ID | File | Depends on | Owner |
|---|---|---|---|---|---|
| Sun 22 | T00 Skeleton + CI | S-3 | tasks/00-setup.md | — | A |
| Mon 23 | T01 Live CLI | V-1 | tasks/01-spike.md | T00 | A |
| Mon 23 | T02 Replay + noise + CSV | V-2 | tasks/01-spike.md | T01 | A |
| Mon 23 | T03 Dummy tool + barge-in | V-3, V-4 | tasks/01-spike.md | T01 | A |
| Mon 23 | **GATE 18:00** (human) | V-5, V-6 | docs/spike-report.md | T02, T03 | A+B |
| Mon 23 | T04 Corpus + seed generator | D-1 | tasks/02-knowledge-mock.md | T00, scenarios.yaml | B |
| Tue 24 | T05 Ingest job | D-3 | tasks/02-knowledge-mock.md | T04 + human review | A |
| Tue 24 | T06 Retriever | D-4 | tasks/02-knowledge-mock.md | T05 | A |
| Tue 24 | T07 Recall eval | D-5 | tasks/02-knowledge-mock.md | T06 + gold labels | B |
| Tue 24 | T08 ops-mock service | A-1 | tasks/02-knowledge-mock.md | T00 | B |
| Tue 24 | T09 Adapters + contract suite | A-2 | tasks/02-knowledge-mock.md | T08 | A |
| Wed 25 | T10 Relay WS + Live session | R-1, R-5 | tasks/03-relay-client.md | GATE | A |
| Wed 25 | T11 Tool dispatcher | R-2 | tasks/03-relay-client.md | T10, T06, T09 | A |
| Wed 25 | T12 ConfirmationGuard | R-3 | tasks/03-relay-client.md | T11 | A |
| Wed 25 | T13 Metrics | R-4 | tasks/03-relay-client.md | T10 | A |
| Wed 25 | T14 Web audio core | C-1 | tasks/03-relay-client.md | T10 protocol | B |
| Wed 25 | T15 Firebase Auth | C-2 | tasks/03-relay-client.md | T14 | B |
| Thu 26 | T16 UI panels + protocol doc | C-3, C-4 | tasks/04-ui-deploy.md | T14, T13, T12 | B |
| Thu 26 | T17 Deploy | DEP-1 | deploy-prompt.md | T12, T16 | A |
| Thu 26 | T18 Smoke test | T-1 | tasks/04-ui-deploy.md | T17 | A |
| Thu 26 | **CHECKPOINT 18:00**: Phase 2 go/no-go | CP-2 | docs/decisions.md | T18 | A+B |
| Fri 27 | T19 Sheets ServiceRequestAdapter | A-3 | tasks/05-real-hardening-eval.md | CP-2 | A |
| Fri 27 | T20 Sheets StockAdapter | A-4 | tasks/05-real-hardening-eval.md | CP-2 | B |
| Fri 27 | T21 Resilience | R-6 | tasks/05-real-hardening-eval.md | T17 | A |
| Fri 27 | T22 Voice eval + judge | E-1 | tasks/05-real-hardening-eval.md | T17 | B |
| Fri 27 | T23 (stretch) Field notes | X-1 | tasks/05-real-hardening-eval.md | E-2 green by 16:00 | A |
| Fri 27 | **CODE FREEZE 21:00**, tag v1.0 | FRZ | — | — | A+B |
| Sat 28 | T24 Docs | DOC-1 | tasks/06-docs.md | FRZ | B |
| Sun 29 | VER-1 Verification | VER-1 | verification-prompt.md | T24 | A |

**Critical path:** T00 → T01 → T03 → GATE → T10 → T11 → T12 → T14 → T16 → T17 → T18 → recording → submit.

**Cut order if behind:** T23 → T20 (keep mock van stock) → image input → eval to 20 runs → T19 (stay on mock only).

Supporting specs: `../contracts/`, `../prompts/`, `mock-data-spec.md`, `../data/spec/scenarios.example.yaml`.
