// Pure view logic for the T14 page (T16 builds the real panels on top of it).

import type { ActionStatus, ActionType, ActionUpdateEvent, LatencyEvent } from "./protocol";

/** The single action card: only the latest pending action has one (decision 48). */
export interface Card {
  confirmationId: string;
  actionType: ActionType;
  /** The guard's exact read-back, shown as is. */
  readback: string;
  status: ActionStatus;
  note: string | null;
  /** Confirm/Cancel are live only while the action is pending. */
  canDecide: boolean;
}

/** Apply one action_update to the card. */
export function nextCard(card: Card | null, ev: ActionUpdateEvent): Card | null {
  const same = card !== null && card.confirmationId === ev.confirmation_id;
  if (ev.status === "pending") {
    if (same && ev.reason) {
      const note = ev.reason === "checking" ? "Checking with the system…" : "The system did not confirm it yet.";
      return { ...card, note };
    }
    return {
      confirmationId: ev.confirmation_id,
      actionType: ev.action_type,
      readback: ev.readback_text ?? "",
      status: "pending",
      note: null,
      canDecide: true,
    };
  }
  if (!same) return card; // an update for an action that is not on the card
  switch (ev.status) {
    case "refused":
      return { ...card, note: `Not confirmed (${ev.reason ?? "refused"}): say yes clearly or tap Confirm.` };
    case "committed": {
      const check = ev.post_check ? ` · post-check ${ev.post_check.flag}: ${ev.post_check.summary_en}` : "";
      return { ...card, status: "committed", canDecide: false, note: `Done: ${ev.external_id ?? ""}${check}` };
    }
    case "cancelled":
      return ev.reason === "superseded" ? null : { ...card, status: "cancelled", canDecide: false, note: "Cancelled." };
    case "expired":
      return { ...card, status: "expired", canDecide: false, note: "Expired: ask Kural to propose it again." };
    case "failed":
      return { ...card, status: "failed", canDecide: false, note: "Failed: nothing was changed." };
    default:
      return card;
  }
}

function ms(v: number | null | undefined): string | null {
  return v === null || v === undefined ? null : `${Math.round(v)} ms`;
}

/** One line for the latency event (T13): client TTFA first. */
export function formatLatency(ev: LatencyEvent): string {
  const parts = [`Turn ${ev.turn_id}`, `TTFA ${ms(ev.ttfa_ms) ?? "—"}`];
  const relay = ms(ev.hops.relay_first_audio_ms);
  if (relay) parts.push(`relay ${relay}`);
  const tools = ms(ev.hops.tool_total_ms);
  if (tools) parts.push(`tools ${tools}`);
  if (ev.grounded) parts.push("grounded");
  if (typeof ev.cost_est_usd === "number") parts.push(`$${ev.cost_est_usd.toFixed(4)}`);
  if (ev.readback_matched === true) parts.push("read-back ✓");
  if (ev.readback_matched === false) parts.push("read-back ✗");
  return parts.join(" · ");
}

/** The "How to try" box for reviewers (sign-in and main screens). */
export const HOW_TO_TRY = {
  what: "Kural is a voice assistant for telecom field engineers: ask about fibre, Wi-Fi or DTH TV faults in Tamil, Tanglish or English, and it answers aloud with sources.",
  mic: "Press Start and allow the microphone, then speak. No microphone? Type in the text box instead.",
  samples: [
    "88107 connection-la net illa, ONT-la red light blink pannudhu → then say \"SVC-88107\"",
    "SVC-88112 Wi-Fi evening-la romba slow. Remote-a check panni fix pannunga.",
    "What should I check first when the ONT shows a red LOS light?",
  ],
  fictional: "All data is fictional: no real customers, operator or people.",
} as const;
