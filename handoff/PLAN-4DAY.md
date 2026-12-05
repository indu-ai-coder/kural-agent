# 4-day build tracker (compressed plan)

> Replaces the dates in `handoff/README.md`. **Re-dated 1 Dec:** Day 1 = Tue 1 Dec, submission at the end of Day 4. **Re-dated again 3 Dec:** Day 3 slipped (Thu 3 Dec went to retrieval polish and reviews), so Day 3 = **Fri 4 Dec** and Day 4 = **Sat 5 Dec**, submission end of Sat 5 Dec; scope unchanged. Judges' shortlist feedback (1 Dec) is folded in as the "Feedback" rows.
> Tick a box when its acceptance criteria in `handoff/tasks/*.md` pass. **You** = human task, **CC** = Claude Code.

## Scope cuts to fit 4 days
| Original | 4-day version | Why it's safe |
|---|---|---|
| 20 scenarios, ~150 corpus docs | **10 scenarios, ~40–50 docs** | Still covers Know / Raise / Fix and every source type and language direction |
| 40 gold queries, 20 voice scenarios | **20 gold queries, 8 voice scenarios** (quiet + noisy) | Enough for Recall@5, latency and judge numbers |
| Sheets for SRs **and** van stock (T19 + T20) | **SRs in Sheets only** (T19); van stock stays on ops-mock | The brief accepts mocked systems; one live Sheet row is the visible "real" action |
| T21 full resilience | **Adapter timeouts + simple reconnect** only | Demo is a single take |
| T23 spoken field notes (bonus) | **Cut**: shown as "Next" in the deck | Optional in the brief |
| VER-1 full audit | **30-minute checklist** on Day 4 | Same checks, less ceremony |

## Day 0 (done)
- [x] Design, contracts, prompts, idea deck (telecom)
- [x] T00 skeleton + CI (branch `t00-skeleton`)

## Day 1 · Tue 1 Dec: prove the voice core, start the data
| ✓ | Task | Owner | Notes |
|---|---|---|---|
| [x] | Install ffmpeg (`winget install Gyan.FFmpeg`) | You | 5 min |
| [x] | Record 10 clips (5 TA, 3 Tanglish, 2 EN, 16 kHz mono) + 1 street-noise file → `spike/audio/` | You | 30 min; phone voice memos are fine |
| [x] | T01 Live CLI (mic → Gemini Live → speaker) | CC | Text smoke test passed (Tamil audio, 920 ms); run the spoken checklist in `spike/README.md` |
| [x] | T02 replay + noise + CSV | CC | Both models run: TTFA p50 2.5-flash 1.8 s, 3.8-live 1.3 s (quiet ≈ street @10 dB); see prompt-log T02 |
| [x] | T03 dummy tool + barge-in | CC | search_knowledge called on every hero turn; barge-in p50 3.8-live 481 ms, 2.5-flash 553 ms |
| [x] | **GATE (by 14:00):** model, region, VAD in `docs/spike-report.md` | You | PASS: gemini-3.8-live, us-central1, VAD 500 ms (decision 28); human to confirm by listening |
| [x] | Create Firestore `(default)` DB in the gate's region | You + CC | Created 1 Dec in us-central1 (Native, free tier) |
| [x] | Write 10 scenarios in `data/spec/scenarios.yaml` (format: `scenarios.example.yaml`) | **You** | CC drafted (`Kural-Field-Scenarios-Draft.docx`), human accepted 30 Nov with defaults; 10-min human pass on sample questions + S01/S02/S05 still open |
| [x] | T04a deterministic seed (services, line state, van stock, diag rules) | CC | 30 services, 40 stock rows; scenario states pinned; contract 2.1 (decision 29) |
| [x] | T08 ops-mock service + `scripts/seed.py` | CC | Contract-exact API + /ui pages; 60 tests (28 on the emulator, needs JDK 25) |
| [x] | T09 adapters (mock) + contract suite | CC | Contract suite green on the emulator; execute(service_id, …) per decision 32 |
| [ ] | Listen to `spike/out/audio`, confirm gate Y/N, score Tamil voice; pick a female voice (`LIVE_VOICE_NAME`) | You | 20 min |
| [ ] | Redeem Google Cloud credits on `kural-agent-indu`; save shortlist email as `docs/screenshots/E01-shortlisted.png` | You | 10 min |

## Day 2 · Wed 2 Dec: knowledge and the relay
| ✓ | Task | Owner | Notes |
|---|---|---|---|
| [x] | T04b corpus generation (~40–50 docs) | CC | 43 docs (22 scenario + 21 distractors), all valid; text models on `global` (decision 33) |
| [ ] | Review generated Tamil chats + SOPs (set `reviewed_by`) | **You** | 1 h; fix unnatural Tamil |
| [x] | T05 ingest → Firestore + vector index | CC | 100 chunks embedded in Firestore, index READY; rerun skips unchanged |
| [x] | T06 retriever (dual query + RRF) | CC | Acceptance met: Tamil chat + English source in top 5 for S01 (ta/tanglish/en) and S07; cabinet list (decision 36) |
| [x] | Write 20 gold queries (CC drafts, you correct) | You + CC | Drafts 2 Dec (c258bab); reviewed 3 Dec (ChatGPT-assisted, applied by Claude, human-approved); `reviewed_by` set |
| [x] | T07 Recall@5 report (with and without `query_en`) | CC | Reviewed gold (3 Dec): adopted+en doc 0.98 / chunk 0.86 (n = 18), draft was 0.92 / 0.79; chunk ≥ 0.8, so no cabinet experiment (decision 37) |
| [x] | T10 relay WebSocket + Live session | CC | Real gemini-3.8-live run OK; resumption on go_away + reconnect on 1006 (decision 38) |
| [x] | T11 tool dispatcher (5 read tools) | CC | Acceptance on the typed S01 question + S10 with live_system_v4 (decision 40); the no-ID clip + typed "SVC-88107" is voice scenario V01; get_service adds cabinet incidents (decision 41) |
| [ ] | **Feedback:** ask 2–3 colleagues to record the 8 voice-eval lines; record one set at a real roadside | You | 30 min; used in T22 |

## Day 3 · Fri 4 Dec: actions, UI, cloud
| ✓ | Task | Owner | Notes |
|---|---|---|---|
| [x] | T12 confirmation guard + propose/confirm + post-check | CC | 70 new tests; live SR + fix committed via the guard; decisions 45 (write timeout = unknown, stay pending) and 46 (dedupe proposals). Open: spoken read-back fidelity (prompt decision) |
| [x] | T13 metrics + latency event | CC | Done 4 Dec (decision 50): one latency event + one turns doc per user turn; cost from usage; read-back rate and resolved/escalated per session. Add read-back fidelity: `LiveSessionManager.readback_checks` (decision 48) → readback_mismatch count/rate per session in the turns docs and the latency event. Feedback: also log per session resolved (answer or fix with post_check ok) vs escalated (SR) as a first-time-fix proxy |
| [x] | T14 web audio core (mic, playback, barge-in flush) | CC | Done 4 Dec (decisions 51, 52): live test 6 turns, barge-in, client TTFA every turn; VAD blips < 250 ms ignored, one real vad_end per turn, barge-in flush time logged. Keep sending mic frames (silence too) until the reply starts. Action card shows the guard's exact `readback_text`; only the latest pending action has a card (decision 48) |
| [x] | T15 Firebase Auth sign-in | CC | Done 4 Dec (decision 53): any Google account; fresh token per connect, one 4401 refresh+retry; How-to-try box; typed mode without a mic. Live: real-token session with SR-20001 committed. T21-lite proposal (per-user daily cap) in the prompt-log |
| [x] | T16 UI panels (follows slide 6 wireframe) | CC | Done 4 Dec: header pill + mic (tap or push-to-talk), conversation with TA/Tanglish/EN tags + interrupted marker, sources with TA badges and spoken-card highlight, action card for every state (SR ID or RA ID + post_check), latency chips (green <1 s, amber <2.5 s, red) with p50 + hops, tool line, typed box, Debug log collapsed; fixed-height panels; 390 px layout |
| [x] | T17 deploy (relay, ops-mock, web) | CC + You | Done 4 Dec (decisions 55–59; docs/deploy.md): web.app sign-in + spoken answer on Cloud Run verified by Indu. Approve IAM / console steps. **Relay on Cloud Run: request timeout 3600 s (long WebSockets) and session affinity on**; relay service account needs `roles/run.invoker` on ops-mock |
| [x] | T18 smoke test on cloud (S01 Raise, S02 Fix) | CC | Done 4 Dec (decision 61): S01 SR-20001 committed, S02 remote fix committed, no repeated answers after decision 60. Fixed: guard refused Tamil-script "எஸ்." / "கன்ஃபார்ம்". Seen: first tool call after the redeploy hit a cold ops-mock (6.9 s) → "system unavailable"; use ops-mock min-instances 1 while recording. Original note: re-measure the write path on Cloud Run: from the laptop a Firestore call is ~770 ms (transaction ~1.1 s, 2.2 s cold) and an SR POST 4.6–8.4 s (~8 sequential round trips; replay 0.3 s); expect well under 1 s in-region. Check how often `checking` appears (decision 47) |
| [x] | **CHECKPOINT (Fri 4 Dec, 20:00):** hero flow works on cloud? **Green (4 Dec): S01 + S02 committed on Cloud Run, so T19 goes ahead** | You | If not, Day 4 morning fixes it and T19 is skipped |

## Day 4 · Sat 5 Dec: real backend, evidence, submit
| ✓ | Task | Owner | Notes |
|---|---|---|---|
| [ ] | Create "Kural Field Ops" Google Sheet, share with relay service account | You | 10 min |
| [x] | T19 Sheets ServiceRequestAdapter (only if checkpoint was green) | CC | Done 5 Dec (decision 62): `SR_BACKEND=sheets`; SR-<20000+row> IDs, idempotency-key lookup, row deep link, `list_open` by service/cabinet; contract suite passes on a fake and live on the sheet; `scripts/sheets_setup.py [--reset]` |
| [ ] | **Feedback:** `NETOPS_BACKEND=usp` adapter: TR-069/TR-369 (USP)-style parameter get/set against a device-management simulator; implements the `NetworkOpsAdapter` interface as of decision 32 (no further change) | CC | Only if the checkpoint was green; documents the path to live diagnostics |
| [ ] | T21-lite timeouts + reconnect | CC | |
| [ ] | T22 eval: 8 voice scenarios × quiet/noisy + judge | CC | Before the final report: re-run T07 once on the final corpus (decision 44). You spot-check ~20% of judge scores (20 min). `data/eval/voice_scenarios.yaml` started with V01 (two-turn: no-ID clip, then typed ID; a turn may be `text`) |
| [ ] | **Feedback:** timed task study: 3–5 people solve 3 scenario faults by manual document search vs with Kural (time to correct fix, correct or not) | You + CC | 1–2 h; results in `docs/eval-report.md` as a first-time-fix proxy, clearly labelled |
| [ ] | Record 4–6 eval clips with noise (`scripts/mix_noise.ps1`) | You | 20 min |
| [ ] | T24 docs from measured numbers (README, architecture, roi, eval-report) | CC | |
| [ ] | **Record demo video**: Know → Fix → Raise in one take, interruption, Tanglish in noise, latency on screen, Sheet row appears | **You** | 1–1.5 h incl. retakes |
| [ ] | LinkedIn post (CC drafts) | You | 20 min |
| [ ] | Quick verification checklist; push to GitHub; submit | You + CC | Fill Team Leader Name in the deck |

## Parallel work to save time
- While CC builds T01–T03, **you** write scenarios (Day 1) — the biggest human item.
- Web (T14–T16) does not depend on the relay internals: it can run in a separate Claude Code session on Day 2–3 in its own worktree.
- Corpus review (Day 2) overlaps with CC building T10/T11.

## Risks to watch
| Risk | Early signal | Fallback |
|---|---|---|
| Tamil/Tanglish understanding in noise below target | GATE results | Narrow to Tanglish + English; keep Tamil for Know answers only |
| Live model region / latency | GATE TTFA | Choose the region with best TTFA; keep Firestore there |
| Smart App Control blocks the venv | `uv sync` errors | Retry; mark `.venv` trusted |
| Cloud deploy issues on Day 3 | T17 errors | Record the demo against the local stack; deploy after |
