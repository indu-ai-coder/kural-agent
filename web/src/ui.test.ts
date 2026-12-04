import { describe, expect, it } from "vitest";

import type { ActionUpdateEvent } from "./protocol";
import { type Card, formatLatency, nextCard } from "./ui";

const READBACK = "Raise a P1 service request to the fibre team for cabinet CAB-C14: splitter fault. Confirm?";

function update(over: Partial<ActionUpdateEvent>): ActionUpdateEvent {
  return {
    type: "action_update",
    confirmation_id: "ca_AAAAAAAAAAAA",
    action_type: "create_service_request",
    status: "pending",
    ...over,
  };
}

const pending = (cid = "ca_AAAAAAAAAAAA") => nextCard(null, update({ confirmation_id: cid, readback_text: READBACK }));

describe("nextCard", () => {
  it("shows the guard's exact read-back for a pending action", () => {
    expect(pending()).toEqual<Card>({
      confirmationId: "ca_AAAAAAAAAAAA",
      actionType: "create_service_request",
      readback: READBACK,
      status: "pending",
      note: null,
      canDecide: true,
    });
  });

  it("a newer proposal replaces the card; the superseded one's cancel removes nothing new", () => {
    const old = pending("ca_OLD000000000");
    const superseded = nextCard(old, update({ confirmation_id: "ca_OLD000000000", status: "cancelled", reason: "superseded" }));
    expect(superseded).toBeNull();
    const fresh = nextCard(superseded, update({ confirmation_id: "ca_NEW000000000", readback_text: "Move …" }));
    expect(fresh?.confirmationId).toBe("ca_NEW000000000");
    // the guard may also send the new pending first: the old cancel then leaves it alone
    expect(nextCard(fresh, update({ confirmation_id: "ca_OLD000000000", status: "cancelled", reason: "superseded" }))).toBe(fresh);
  });

  it("refused keeps the card pending; checking adds a note without a new card", () => {
    const card = pending();
    const refused = nextCard(card, update({ status: "refused", reason: "same_turn" }));
    expect(refused?.status).toBe("pending");
    expect(refused?.canDecide).toBe(true);
    expect(refused?.note).toContain("same_turn");
    const checking = nextCard(card, update({ status: "pending", reason: "checking" }));
    expect(checking?.readback).toBe(READBACK);
    expect(checking?.note).toBe("Checking with the system…");
  });

  it("final states disable the buttons", () => {
    const card = pending();
    const done = nextCard(card, update({ status: "committed", external_id: "SR-20418" }));
    expect(done?.canDecide).toBe(false);
    expect(done?.note).toBe("Done: SR-20418");
    for (const status of ["cancelled", "expired", "failed"] as const) {
      expect(nextCard(card, update({ status }))?.canDecide).toBe(false);
    }
    const fix = nextCard(card, update({ status: "committed", external_id: "RA-1", post_check: { flag: "ok", summary_en: "5 GHz ch 36" } }));
    expect(fix?.note).toBe("Done: RA-1 · post-check ok: 5 GHz ch 36");
  });
});

describe("formatLatency", () => {
  it("leads with the client TTFA and skips what is missing", () => {
    expect(
      formatLatency({
        type: "latency",
        turn_id: 3,
        ttfa_ms: 840.4,
        hops: { relay_first_audio_ms: 797, tool_total_ms: null },
        grounded: true,
        cost_est_usd: 0.002166,
        readback_matched: true,
      }),
    ).toBe("Turn 3 · TTFA 840 ms · relay 797 ms · grounded · $0.0022 · read-back ✓");
    expect(formatLatency({ type: "latency", turn_id: 1, hops: {} })).toBe("Turn 1 · TTFA —");
  });
});

describe("HOW_TO_TRY", () => {
  it("covers what Kural is, the mic, three samples, typing and fictional data", async () => {
    const { HOW_TO_TRY } = await import("./ui");
    expect(HOW_TO_TRY.what).toMatch(/field engineers/);
    expect(HOW_TO_TRY.mic).toMatch(/allow the microphone/i);
    expect(HOW_TO_TRY.mic).toMatch(/type/i);
    expect(HOW_TO_TRY.samples).toHaveLength(3);
    expect(HOW_TO_TRY.samples[0]).toContain("SVC-88107");
    expect(HOW_TO_TRY.fictional).toMatch(/fictional/);
  });
});
