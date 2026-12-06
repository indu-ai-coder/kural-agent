# Evidence Log

Screenshot naming: `docs/screenshots/E<nn>-<short-name>.png`

| # | Stage / Day | Tool / Prompt | What happened | Evidence to capture | Status |
|---|---|---|---|---|---|
| 1 | S1 | Claude (coach) | Requirements breakdown, 33 rows incl. SE | Requirements table | To capture |
| 2 | S1 | Human | Problem chosen; staged-coaching project set up | Project instructions screen | To capture |
| 3 | S2 | Human | Judging, timeline, mock→real, recorded demo | Q&A | To capture |
| 4 | S2 | Claude (coach) | Adapter pattern + Day-1 gate proposed | Excerpt | To capture |
| 5 | S3 | Human | Tamil + English chosen | Q&A | To capture |
| 6 | S3 | Claude (coach) | Option scoring (B = 31/35) | Scoring table | To capture |
| 7 | S4 | Web docs | Live model GA + retirement date checked | Vertex model page | To capture |
| 8 | S4 | Claude (coach) | Architecture / sequence / prompt-flow diagrams | Rendered Mermaid | To capture |
| 9 | S5 | Claude (coach) | 7-day plan with gate and checkpoint | Gantt + tables | To capture |
| 10 | S6 | Claude (coach) | Handoff package (this repo scaffold) | Repo tree in GitHub | To capture |
| 11 | Day 0 | GCP / Firebase | Project, APIs, budget alerts, Auth, Hosting | Consoles | Pending |
| 12 | Day 0 | Claude Code | Scaffold + CI (T00) | Session screenshot + green CI | To capture (CI runs once the repo is on GitHub) |
| 13 | Day 1 | Claude Code + Gemini Live | Spike CLI, replay, tool cycle, barge-in | Terminal + spike-report.md | Pending |
| 14 | Day 1 | Human | GATE decision | decisions.md row | Pending |
| 15 | Day 1–2 | Gemini (P-G1) + Human | Corpus generated and reviewed | Before/after diff of a Tamil chat | Pending |
| 16 | Day 2 | Firestore / Vertex | Vector index READY, Recall@5 | Console + script output | Pending |
| 17 | Day 3 | Claude Code | ConfirmationGuard + adversarial tests | Test output | Pending |
| 18 | Day 4 | Cloud Run / Firebase | Deploys; hero flow working end to end on cloud | Console + screen recording | Pending |
| 19 | Day 5 | Google Sheets | SR row appears by voice; van stock answered from the sheet | Sheet before/after + video frame | Pending |
| 22 | Day 4–5 | ops-mock | Remote Wi-Fi fix by voice, post-check shows it worked | Action card + diagnostics before/after | Pending |
| 23 | Stage 1 | Claude Code + Human | Use case pivot to telecom field engineers; idea deck | docs/submission/Kural-Idea-Submission-Telecom.pptx + decisions.md #21–22 | To capture |
| 20 | Day 5 | Eval | eval-report.md; prompt v1→v3 effect | Report | Pending |
| 21 | Day 6 | Demo | Continuous take | Video frames | Pending |
| 24 | Stage 1 | Claude Code | Numbered architecture diagram with official Google Cloud icons | docs/assets/architecture.png | To capture |
| 25 | Day 1 | Claude Code · T01 | Live CLI: Tamil in, Tamil audio and transcript out, TTFA per turn, barge-in clears playback | Terminal with USER/AGENT lines in Tamil, `TTFA_MS=` and `[interrupted] playback cleared` | To capture |
| 26 | Day 1 | Claude Code · T02 | Replay CSVs for both Live models (10 clips × quiet/street) with TTFA, false starts and undeclared tool calls | Terminal `[summary]` lines + CSV opened in a spreadsheet | To capture |
| 27 | Day 1 | Claude Code · T03 | Hero clip calls `search_knowledge` with `query_en` 'FTTH ONT LOS red light customer offline troubleshooting'; barge-in p50 481 ms (3.8-live) / 553 ms (2.5-flash) | Terminal `[tool]` lines + `[summary] barge-in` lines | To capture |
| 28 | Day 1 | Claude Code · P-1 | live_system_v2 → v3 on gemini-3.8-live: ack sentences 28 → 12 (Kore) / 18 (Aoede), repeats 8 → 2 / 4, script match 10/19 → 17/19 | `spike/compare.py` table + Kore vs Aoede audio clips | To capture |
| 29 | Day 1 | Claude Code · T08 | ops-mock demo pages: SR list with deep links; service page with line state before/after a remote fix | `/ui/service-requests` and `/ui/services/SVC-88112` after the S02 fix | To capture |
| 30 | Day 2 | Claude Code · T04b | Generated corpus: a Tamil NOC chat carrying the CAB-C14 splitter facts in Tamil next to the English SOP; `--check` report 43/43 valid | `data/corpus/chat/CHAT-20261118-NOC.md` beside `sop/SOP-FTTH-07.md`; terminal `--check` summary | To capture |
| 31 | Day 2 | Claude Code · T05 | Ingest into Firestore: 43 docs → 100 chunks with 768-d vectors; rerun skips all 100; vector index READY | Terminal summary lines + Firestore console kb_chunks document showing `embedding` (Vector) and `summary_en` | To capture |
| 32 | Day 2 | Claude Code · T06 | Cross-language retrieval: step-by-step table showing the Tamil CAB-C14 chat going from rank 16–20 to the top 5 with the cabinet list; live acceptance 4/4 | `scripts/probe_retrieval.py` output table + `pytest -m live tests/relay` passing | To capture |
| 33 | Day 2 | Claude Code · T07 | Recall@5 report: step 0 vs adopted retriever, with/without service ID, cross-language directions, latency | `docs/eval-report.md` Recall@5 section | To capture |
| 34 | Day 2 | Claude Code · T10 | Relay end to end with gemini-3.8-live: ready, language-tagged transcripts, tool call, resume_update handles, Tamil reply | `scripts/ws_cli.py` terminal output | To capture |
| 35 | Day 2 | Claude Code · T11 + P-2 | Grounded hero answer combining the English SOP and the Tamil NOC chat (CAB-C14 splitter alarm, 9 customers) with get_service + run_diagnostics; S10 says not in the documents and offers a NOC SR | `scripts/ws_cli.py` outputs for S01 typed and S10 (v4) | To capture |
| 36 | Day 3 | Claude Code · T11 follow-up | Late service ID: after the engineer says only the ID, Kural names the CAB-C14 splitter alarm from the Tamil NOC chat (citations panel shows CHAT-20261118-NOC + TKT-5521 from get_service) | `scripts/ws_cli.py --wav data/eval/audio/V01.wav --followup SVC-88107` output | To capture |
| 37 | Day 3 | Claude Code · T11 follow-up | Dated, cited cabinet incident: after only the service ID, Kural says "-31.2 dBm, adhu LOS … November 18 NOC chat-la CAB-C14 splitter alarm, 9 customers LOS"; citations show the chat with its date | `scripts/ws_cli.py --wav data/eval/audio/V01.wav --followup SVC-88107` | To capture |
| 38 | Day 3 | Claude Code · T12 | Spoken SR confirmation: read-back → "sari, podunga" → `action_update` committed SR-20001 and Kural says the ID; remote fix with `post_check` ok (RA-0002) | `scripts/ws_cli.py --text … --followup "sari, podunga"` (action lines) | To capture |
| 39 | Day 3 | Claude Code · T13 | Latency panel data: `[latency] turn 2 … readback=True hops={relay_first_audio_ms, tool_total_ms, adapter_ms}` and a `turns` doc in the Firestore console (usage, cost, readback, outcome; transcripts empty with STORE_TRANSCRIPTS=false) | `scripts/ws_cli.py` output + Firestore console `turns/{session}_0002` | To capture |
| 40 | Day 3 | Claude Code · T13 | Cost growth per turn: input text tokens 3,052 → 7,048 → 10,308 as the context is billed again each turn (0.2 → 1.1 US cents per turn) | Firestore `turns` docs of one session (table or chart) | To capture |
| 41 | Day 3 | Claude Code · T14 | Browser test page: speaking gets a spoken reply; the event log shows `interrupted` (barge-in) and one `latency` event per turn with the client TTFA; Mic line (dBFS, VAD state) | Screenshot of http://localhost:5173 after a 3–4 turn session | To capture |
| 42 | Day 3 | Claude Code · T14 | Action-card stub with the guard's exact read-back and Confirm/Cancel | Screenshot after "Fibre team-ku P1 SR raise pannunga" | To capture |
| 43 | Day 3 | Claude Code · T14 | Barge-in timing in the event log: `barge-in: turn N playback flushed X ms after interrupted` (target < 100 ms) | Screenshot of the event log right after talking over Kural | To capture |
| 44 | Day 3 | Claude Code · T15 | Sign-in screen with the "How to try" box (what Kural is, allow the mic, 3 sample lines, type instead, fictional data) | Screenshot of http://localhost:5173 signed out | To capture |
| 45 | Day 3 | Claude Code · T15 | Signed-in main screen ("Signed in as …", Start, typed box) and a spoken reply | Screenshot after sign-in + one turn | To capture |
| 46 | Day 3 | Claude Code · T16 | Full hero turn on desktop (1080p): pill, "Visit SVC-88107", TA/Tanglish tags, tool line with ms, sources with a Tamil chat card marked TA + EN (highlighted when spoken), action card, latency chips with p50 and hop breakdown | Screenshot at 1920×1080 after the S01 turn + SR raise | To capture |
| 47 | Day 3 | Claude Code · T16 | Phone view (390 px): one column, big mic button, conversation, sources, card, latency strip | Screenshot in DevTools device mode (iPhone 12-class, 390 px) | To capture |
| 48 | Day 3 | Claude Code · T17 | Cloud Run services list (kural-relay public, ops-mock private) + relay revision details: timeout 3600 s, session affinity, min/max instances, service account kural-relay@ | Cloud Run console → Services; kural-relay → Revisions | To capture |
| 49 | Day 3 | Claude Code · T17 | ops-mock Security tab "Require authentication" + its Permissions: kural-relay@ as Cloud Run Invoker | Cloud Run console → ops-mock → Security / Permissions | To capture |
| 50 | Day 3 | Claude Code · T17 | Artifact Registry repo `kural` (relay, ops-mock images) and Firestore TTL policy on pending_actions.expires_at | Artifact Registry console; Firestore → Time-to-live | To capture |
| 51 | Day 3 | Claude Code · T17 | https://kural-agent-indu.web.app signed in, a spoken answer on the cloud stack + Firebase Hosting release | Browser screenshot + Firebase console → Hosting | To capture |
| 52 | Day 4 | Claude Code · T19 | "Kural Field Ops" sheet: the new SR row (SR-2000x) right after "sari, confirm", next to the action card whose link opened it | Sheet in a browser tab beside web.app | Captured: `docs/screenshots/E52-sheet-sr-row.png` (SR-20001, P1, fibre, CAB-C14; 6 Dec) |
| 53 | Day 4 | Claude Code · T16 polish | Polished sign-in screen: Kural logo (waveform + கு), "Thendral Connect · Field Assist", value line, Google button, How-to-try box; Kural favicon in the tab | Browser screenshot of https://kural-agent-indu.web.app before sign-in (1080p, tab bar visible) | Captured: `docs/screenshots/E53-sign-in.png` (6 Dec) |
| 54 | Day 4 | Claude Code · T16 polish | Main screen with the logo in the header: empty state first, then a turn with sources, a pending action card and latency chips; plus the same at 390 px | Browser screenshots 1080p + phone (DevTools device 390 px) | Captured: `docs/screenshots/E54-know-fibre-svc88107.png` (turn with sources; 6 Dec) |
| 55 | Day 5 | Claude Code + Human | Know (DTH): Tamil question on SVC-88124, Kural says கிண்டி (Gindi, prompt v8), Tamil Guindy DTH chat as the source, van stock "Van 11" (v9) | Final demo take | Captured: `docs/screenshots/E55-know-dth-svc88124.png` |
| 56 | Day 5 | Claude Code + Human | Raise: Kural chose P1 from the 9-customer NOC evidence; read-back word for word; "Service request S R, two zero zero zero one raised" (say_id, v7) | Final demo take | Captured: `docs/screenshots/E56-raise-sr-20001.png` |
| 57 | Day 5 | Claude Code + Human | Fix: interruption mid-sentence, "Yes", remote fix committed and verified by the post-check (5 GHz channel 36, 2 neighbours) | Final demo take | Captured: `docs/screenshots/E57-fix-verified-svc88112.png` |
