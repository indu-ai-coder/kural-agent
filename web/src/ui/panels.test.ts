import { describe, expect, it } from "vitest";

import type { ActionUpdateEvent, CitationItem, LatencyEvent, TranscriptEvent } from "../protocol";
import { nextCard, outcomeLine } from "./action-card";
import { mentioned, reduceSources } from "./citations";
import { type Bubble, agentText, reduceConversation } from "./conversation";
import { hopLines, p50, reduceLatency, speed } from "./latency";
import { initialStatus, reduceStatus, reduceTools, toolLine, withPlayback } from "./status";

const tr = (over: Partial<TranscriptEvent>): TranscriptEvent => ({
  type: "transcript",
  turn_id: 1,
  role: "user",
  text: "",
  final: false,
  ...over,
});

describe("status pill", () => {
  it("follows the turn: listening → thinking → speaking → listening", () => {
    let s = reduceStatus(initialStatus(), { type: "ready", session_id: "s", model_id: "gemini-3.8-live", backends: { sr: "sheets", netops: "mock" } }, false);
    expect(s).toMatchObject({ pill: "listening", modelId: "gemini-3.8-live", backend: "Sheets + Network API (mock)" });
    s = reduceStatus(s, tr({ text: "SVC 88107 ONT LOS" }), false);
    expect(s.serviceId).toBe("SVC-88107");
    s = reduceStatus(s, tr({ text: "SVC 88107 ONT LOS", final: true, lang: "tanglish" }), false);
    expect(s.pill).toBe("thinking");
    s = reduceStatus(s, { type: "tool", turn_id: 1, name: "get_service", status: "started" }, false);
    expect(s.pill).toBe("thinking");
    s = withPlayback(s, true);
    expect(s.pill).toBe("speaking");
    s = reduceStatus(s, { type: "turn_complete", turn_id: 1 }, true);
    expect(s.pill).toBe("speaking"); // audio still playing
    expect(withPlayback(s, false).pill).toBe("listening");
  });

  it("shows Reconnecting until the next event, and the mock SR backend honestly", () => {
    let s = reduceStatus(initialStatus(), { type: "ready", session_id: "s", backends: { sr: "mock" } }, false);
    expect(s.backend).toBe("Mock SR system + Network API (mock)");
    s = reduceStatus(s, { type: "reconnecting", attempt: 1 }, false);
    expect(s.pill).toBe("reconnecting");
    s = reduceStatus(s, { type: "resume_update", handle: "h" }, false);
    expect(s.pill).toBe("listening");
  });

  it("the tool line shows the latest turn's tools with their times", () => {
    let a = reduceTools({ turn: null, runs: [] }, { type: "tool", turn_id: 4, name: "search_knowledge", status: "started" });
    a = reduceTools(a, { type: "tool", turn_id: 4, name: "get_service", status: "started" });
    a = reduceTools(a, { type: "tool", turn_id: 4, name: "search_knowledge", status: "ok", ms: 212.4 });
    expect(toolLine(a)).toBe("🔎 search_knowledge 212 ms · 📇 get_service …");
    a = reduceTools(a, { type: "tool", turn_id: 5, name: "run_diagnostics", status: "error", ms: 3000 });
    expect(toolLine(a)).toBe("📡 run_diagnostics error"); // a new turn replaces the line
  });
});

describe("conversation", () => {
  it("partials update one bubble; finals get a language tag; parts of a reply stack", () => {
    let b: Bubble[] = [];
    b = reduceConversation(b, tr({ text: "Wi-Fi romba" }));
    b = reduceConversation(b, tr({ text: "Wi-Fi romba slow", final: true, lang: "tanglish" }));
    b = reduceConversation(b, tr({ role: "agent", text: "Line OK." }));
    b = reduceConversation(b, tr({ role: "agent", text: "Line OK. Channel 6", final: true, lang: "en" }));
    b = reduceConversation(b, tr({ role: "agent", text: "5 GHz-ku", final: false })); // second part
    expect(b.map((x) => [x.role, x.text, x.lang, x.final])).toEqual([
      ["user", "Wi-Fi romba slow", "tanglish", true],
      ["agent", "Line OK. Channel 6", "en", true],
      ["agent", "5 GHz-ku", null, false],
    ]);
    expect(agentText(b, 1)).toBe("Line OK. Channel 6 5 GHz-ku");
  });

  it("interrupted marks the agent bubble that was cut off", () => {
    let b = reduceConversation([], tr({ role: "agent", text: "Simple-a sonna, ONT-ku" }));
    b = reduceConversation(b, { type: "interrupted", turn_id: 1 });
    expect(b[0]).toMatchObject({ interrupted: true, final: true });
  });

  it("a repeated final (a typed turn's echo) is not shown twice", () => {
    let b = reduceConversation([], tr({ text: "SVC-88107", final: true, lang: "en" }));
    b = reduceConversation(b, tr({ text: "SVC-88107", final: true, lang: "en" }));
    expect(b).toHaveLength(1);
  });
});

const item = (over: Partial<CitationItem>): CitationItem => ({
  chunk_id: "SOP-FTTH-07#002",
  doc_id: "SOP-FTTH-07",
  source_type: "sop",
  title: "SOP-FTTH-07 FTTH Optical Signal and LOS Troubleshooting",
  lang: "en",
  snippet: "Red LOS LED means no optical signal",
  ...over,
});
const NOC_CHAT = item({
  chunk_id: "CHAT-20261118-NOC#001",
  doc_id: "CHAT-20261118-NOC",
  source_type: "chat",
  title: "CHAT-20261118-NOC Velachery CAB-C14 Splitter Alarm",
  lang: "mixed",
});

describe("citations", () => {
  it("a new turn replaces the cards; the same turn adds without repeats", () => {
    let s = reduceSources({ turn: null, items: [] }, { type: "citations", turn_id: 3, items: [NOC_CHAT] });
    s = reduceSources(s, { type: "citations", turn_id: 3, items: [NOC_CHAT, item({})] });
    expect(s.items.map((i) => i.chunk_id)).toEqual(["CHAT-20261118-NOC#001", "SOP-FTTH-07#002"]);
    s = reduceSources(s, { type: "citations", turn_id: 4, items: [item({})] });
    expect(s.items).toHaveLength(1);
  });

  it("highlights sources the agent mentioned (doc ID, an ID in the title, or the type word)", () => {
    expect(mentioned(NOC_CHAT, "NOC chat-la CAB-C14 splitter alarm")).toBe(true);
    expect(mentioned(NOC_CHAT, "நவம்பர் 18 NOC சாட்-படி")).toBe(true);
    expect(mentioned(item({}), "SOP padi drop cable power check pannunga")).toBe(true);
    expect(mentioned(item({}), "Drop cable power check pannunga")).toBe(false);
    expect(mentioned(item({}), "")).toBe(false);
  });
});

const upd = (over: Partial<ActionUpdateEvent>): ActionUpdateEvent => ({
  type: "action_update",
  confirmation_id: "ca_AAAAAAAAAAAA",
  action_type: "remote_fix",
  status: "pending",
  readback_text: "Move the Wi-Fi of SVC-88112 to 5 GHz channel 36. Confirm?",
  ...over,
});

describe("action card", () => {
  it("pending shows the exact read-back; a committed fix shows RA ID + verified / not fixed", () => {
    const card = nextCard(null, upd({}));
    expect(card).toMatchObject({ status: "pending", canDecide: true, readback: "Move the Wi-Fi of SVC-88112 to 5 GHz channel 36. Confirm?" });
    const ok = nextCard(card, upd({ status: "committed", external_id: "RA-0002", post_check: { flag: "ok", summary_en: "5 GHz ch 36, 2 neighbours" } }));
    expect(ok?.verified).toBe(true);
    expect(ok && outcomeLine(ok)).toBe("RA-0002 · ✓ verified: 5 GHz ch 36, 2 neighbours");
    const bad = nextCard(card, upd({ status: "committed", external_id: "RA-0003", post_check: { flag: "congested", summary_en: "still congested" } }));
    expect(bad && outcomeLine(bad)).toBe("RA-0003 · ✗ not fixed: still congested");
  });

  it("a committed SR shows its ID and link; other states disable the buttons", () => {
    const sr = nextCard(null, upd({ action_type: "create_service_request", readback_text: "Raise a P1 …" }));
    const done = nextCard(sr, upd({ action_type: "create_service_request", status: "committed", external_id: "SR-20001", url: "http://ops/ui/service-requests/SR-20001" }));
    expect(done && outcomeLine(done)).toBe("Raised SR-20001");
    expect(done?.url).toBe("http://ops/ui/service-requests/SR-20001");
    const refused = nextCard(sr, upd({ status: "refused", reason: "no_explicit_confirmation" }));
    expect(refused?.canDecide).toBe(true);
    expect(refused?.note).toContain("no_explicit_confirmation");
    for (const status of ["cancelled", "expired", "failed"] as const) {
      expect(nextCard(sr, upd({ status }))?.canDecide).toBe(false);
    }
    expect(nextCard(sr, upd({ status: "cancelled", reason: "superseded" }))).toBeNull();
    const checking = nextCard(sr, upd({ status: "pending", reason: "checking" }));
    expect(checking?.note).toBe("Checking with the system…");
  });
});

const lat = (turn: number, ttfa: number | null, hops = {}): LatencyEvent => ({ type: "latency", turn_id: turn, ttfa_ms: ttfa, hops });

describe("latency strip", () => {
  it("colours by speed: green < 1000, amber < 2500, red", () => {
    expect([speed(840), speed(1000), speed(2499), speed(2500), speed(null)]).toEqual(["fast", "ok", "ok", "slow", "none"]);
  });

  it("keeps one row per turn and reports the session p50", () => {
    let rows: LatencyEvent[] = [];
    for (const [t, ms] of [[1, 900], [2, 1600], [3, 800], [4, null]] as const) rows = reduceLatency(rows, lat(t, ms));
    rows = reduceLatency(rows, lat(2, 1500)); // a repeat for turn 2 replaces it
    expect(rows.map((r) => r.turn_id)).toEqual([1, 2, 3, 4]);
    expect(p50(rows)).toBe(900);
    expect(p50([])).toBeNull();
  });

  it("explains the hops in plain words", () => {
    const lines = hopLines({ ...lat(4, 6436, { relay_first_audio_ms: 594, tool_total_ms: 10831, retrieval_ms: 5411, embed_ms: 3434, knn_ms: 1978, adapter_ms: 4602 }), grounded: true, cost_est_usd: 0.028155, readback_matched: true });
    expect(lines).toEqual([
      "Time to first audio (you stop → Kural speaks): 6.4 s",
      "Relay: speech end → first audio 594 ms",
      "Tools: 10831 ms",
      "Knowledge search: 5411 ms (embed 3434, search 1978 ms)",
      "Network / SR systems: 4602 ms",
      "Grounded in company documents",
      "Estimated model cost: $0.0282",
      "Read-back matched the action ✓",
    ]);
  });
});
