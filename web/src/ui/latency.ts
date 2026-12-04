// Latency strip state: per-turn TTFA chips coloured by speed, hop breakdown, session p50.

import type { LatencyEvent } from "../protocol";

export const FAST_MS = 1000;
export const OK_MS = 2500;

export type Speed = "fast" | "ok" | "slow" | "none";

export function speed(ttfa: number | null | undefined): Speed {
  if (ttfa === null || ttfa === undefined) return "none";
  return ttfa < FAST_MS ? "fast" : ttfa < OK_MS ? "ok" : "slow";
}

/** One latency event per turn (T13); a repeat for the same turn replaces it. */
export function reduceLatency(rows: LatencyEvent[], ev: LatencyEvent): LatencyEvent[] {
  return [...rows.filter((r) => r.turn_id !== ev.turn_id), ev].sort((a, b) => a.turn_id - b.turn_id);
}

/** Median client TTFA of the session (turns without one are skipped). */
export function p50(rows: LatencyEvent[]): number | null {
  const v = rows.map((r) => r.ttfa_ms).filter((x): x is number => typeof x === "number").sort((a, b) => a - b);
  if (v.length === 0) return null;
  const mid = Math.floor(v.length / 2);
  return v.length % 2 ? (v[mid] ?? null) : ((v[mid - 1] ?? 0) + (v[mid] ?? 0)) / 2;
}

export function seconds(ms: number | null | undefined): string {
  return ms === null || ms === undefined ? "—" : `${(ms / 1000).toFixed(1)} s`;
}

/** The hop breakdown shown when a turn's chip is tapped. */
export function hopLines(r: LatencyEvent): string[] {
  const h = r.hops;
  const lines = [`Time to first audio (you stop → Kural speaks): ${seconds(r.ttfa_ms)}`];
  if (h.relay_first_audio_ms != null) lines.push(`Relay: speech end → first audio ${Math.round(h.relay_first_audio_ms)} ms`);
  if (h.tool_total_ms != null) lines.push(`Tools: ${Math.round(h.tool_total_ms)} ms`);
  if (h.retrieval_ms != null) {
    const parts = [h.embed_ms != null ? `embed ${Math.round(h.embed_ms)}` : "", h.knn_ms != null ? `search ${Math.round(h.knn_ms)}` : ""];
    lines.push(`Knowledge search: ${Math.round(h.retrieval_ms)} ms (${parts.filter(Boolean).join(", ")} ms)`);
  }
  if (h.adapter_ms != null) lines.push(`Network / SR systems: ${Math.round(h.adapter_ms)} ms`);
  lines.push(r.grounded ? "Grounded in company documents" : "No document search this turn");
  if (typeof r.cost_est_usd === "number") lines.push(`Estimated model cost: $${r.cost_est_usd.toFixed(4)}`);
  if (r.readback_matched === true) lines.push("Read-back matched the action ✓");
  if (r.readback_matched === false) lines.push("Read-back differed from the action ✗");
  return lines;
}
