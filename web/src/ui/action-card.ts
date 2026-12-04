// Action card state: only the latest pending action has a card (decision 48). It shows the
// guard's exact read-back while pending, then the outcome: the SR ID (with a link), or for a
// remote fix the RA ID plus the post-check (verified / not fixed).

import type { ActionStatus, ActionType, ActionUpdateEvent } from "../protocol";

export interface Card {
  confirmationId: string;
  actionType: ActionType;
  /** The guard's exact read-back, shown as is. */
  readback: string;
  status: ActionStatus;
  note: string | null;
  /** Confirm/Cancel are live only while the action is pending. */
  canDecide: boolean;
  externalId: string | null;
  url: string | null;
  /** Remote fix only: did the relay's re-check after the fix pass? */
  verified: boolean | null;
  checkSummary: string | null;
}

export const ACTION_LABEL: Record<ActionType, string> = {
  create_service_request: "Service request",
  remote_fix: "Remote fix",
  capture_note: "Field note",
};

const empty = { externalId: null, url: null, verified: null, checkSummary: null } as const;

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
      ...empty,
    };
  }
  if (!same) return card; // an update for an action that is not on the card
  switch (ev.status) {
    case "refused":
      return { ...card, note: `Not confirmed (${ev.reason ?? "refused"}): say yes clearly or tap Confirm.` };
    case "committed":
      return {
        ...card,
        status: "committed",
        canDecide: false,
        note: null,
        externalId: ev.external_id ?? null,
        url: ev.url ?? null,
        verified: ev.post_check ? ev.post_check.flag === "ok" : null,
        checkSummary: ev.post_check?.summary_en ?? null,
      };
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

/** The outcome line for a committed card. */
export function outcomeLine(card: Card): string | null {
  if (card.status !== "committed") return null;
  if (card.actionType === "remote_fix") {
    const check = card.verified === null ? "" : card.verified ? " · ✓ verified" : " · ✗ not fixed";
    return `${card.externalId ?? "Done"}${check}${card.checkSummary ? `: ${card.checkSummary}` : ""}`;
  }
  return `Raised ${card.externalId ?? ""}`.trim();
}
