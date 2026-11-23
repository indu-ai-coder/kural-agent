# Day 4 (Thu 26 Nov): UI panels, deploy, hero flow on cloud

---
## T16 · C-3 + C-4 · Demo-grade UI panels and final protocol doc

**Context:** Audio core (T14) and auth (T15) work. The UI is what judges see in the video: it must make **understanding, grounding, actions and latency** obvious at a glance on a laptop screen recording and on a phone.

**Goal:** a single-page layout with:
1. **Header:** status pill (Listening / Thinking / Speaking / Reconnecting), model ID, backend badge (`mock` / `sheets`), big mic button (tap to start/stop) and a push-to-talk option.
2. **Conversation panel:** user and agent transcript bubbles per turn (partial → final), language tag per bubble (TA / Tanglish / EN, from the relay's `lang_detected`, or a simple script-based heuristic on the client), an "interrupted" marker.
3. **Citations panel:** cards per `citations` event: source-type icon, title, language badge (a Tamil chat card should visibly say TA), snippet, chunk_id; highlight cards whose title or short name appears in the agent transcript.
4. **Action card:** states pending (shows readback, Confirm / Cancel buttons → `ui_decision`), committed (WO ID, link to the mock UI / the Sheet row), cancelled, refused (reason), failed.
5. **Latency strip:** per-turn TTFA in ms with colour (green < 1000, amber < 2500, red), expandable hop breakdown; a session p50.
6. **Typed fallback** input box.
7. **Tool activity** line: "🔎 search_knowledge 212 ms".

**Files:** `web/src/ui/{layout.ts,conversation.ts,citations.ts,action-card.ts,latency.ts,status.ts}`, `web/src/styles.css`, tests for reducers / state logic. Update `docs/api.md` with any final protocol details and add an "events timeline" example of one full hero turn.

**Acceptance:** the hero flow shows all 6 elements; readable at 1080p recording and on a 390 px wide phone; no layout jumps while audio streams.

**Do not:** add a framework; animate in ways that distract from the content.

---
## T17 · DEP-1 · Deploy everything

Use **`handoff/deploy-prompt.md`** as the task prompt.

---
## T18 · T-1 support · Cloud smoke test

**Goal:** `uv run python scripts/smoke.py --relay wss://... --audio data/eval/audio/S01_tanglish.wav [--noise ...]` signs in with a test Firebase user (custom token via the Admin SDK in a dev-only script, or ID token from env), streams the hero clip, waits for: transcript, citations (≥ 2 sources, ≥ 1 non-English), agent audio, then streams `S01_confirm.wav` → expects `action_update committed`. Prints PASS/FAIL per check and TTFA. Exit code non-zero on failure.

**Files:** `scripts/smoke.py`.

**Acceptance:** PASS against the deployed stack 4 out of 5 times.
