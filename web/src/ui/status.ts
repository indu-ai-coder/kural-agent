// Header state (status pill, model, backend badge, visited service) and the tool activity line.

import type { ReadyEvent, RelayEvent, ToolEvent } from "../protocol";

export type Pill = "idle" | "connecting" | "listening" | "thinking" | "speaking" | "reconnecting" | "ended";

export const PILL_TEXT: Record<Pill, string> = {
  idle: "Not started",
  connecting: "Connecting…",
  listening: "Listening",
  thinking: "Thinking",
  speaking: "Speaking",
  reconnecting: "Reconnecting…",
  ended: "Session ended",
};

export interface StatusState {
  pill: Pill;
  modelId: string | null;
  backend: string | null;
  serviceId: string | null;
}

export const initialStatus = (): StatusState => ({ pill: "idle", modelId: null, backend: null, serviceId: null });

const SERVICE = /SVC[\s-]?(\d{5})/i;

/** "Sheets + Network API" from `ready.backends` (mock systems are labelled as such). */
export function backendLabel(backends: ReadyEvent["backends"]): string {
  const sr = backends?.sr === "sheets" ? "Sheets" : "Mock SR system";
  return `${sr} + Network API (mock)`;
}

/** Apply one relay event to the header state. `playing` = model audio is still playing. */
export function reduceStatus(s: StatusState, ev: RelayEvent, playing: boolean): StatusState {
  const text = ev.type === "transcript" ? ev.text : "";
  const found = SERVICE.exec(text);
  const next: StatusState = found ? { ...s, serviceId: `SVC-${found[1]}` } : { ...s };
  switch (ev.type) {
    case "ready":
      return { ...next, pill: "listening", modelId: ev.model_id ?? null, backend: backendLabel(ev.backends) };
    case "reconnecting":
      return { ...next, pill: "reconnecting" };
    case "transcript":
      if (ev.role === "agent") return { ...next, pill: "speaking" };
      return { ...next, pill: ev.final ? "thinking" : "listening" };
    case "tool":
      return ev.status === "started" ? { ...next, pill: "thinking" } : next;
    case "interrupted":
      return { ...next, pill: "listening" };
    case "turn_complete":
      return playing ? next : { ...next, pill: "listening" };
    case "action_update":
      return typeof ev.payload?.["service_id"] === "string"
        ? { ...next, serviceId: ev.payload["service_id"] as string }
        : next;
    default:
      return s.pill === "reconnecting" ? { ...next, pill: "listening" } : next;
  }
}

/** Playback started or drained: Speaking while audio plays, then back to Listening. */
export function withPlayback(s: StatusState, playing: boolean): StatusState {
  if (playing && s.pill !== "reconnecting") return { ...s, pill: "speaking" };
  if (!playing && s.pill === "speaking") return { ...s, pill: "listening" };
  return s;
}

// ------------------------------------------------------------------ tool activity line
export const TOOL_ICON: Record<string, string> = {
  search_knowledge: "🔎",
  get_service: "📇",
  run_diagnostics: "📡",
  check_van_stock: "📦",
  get_open_requests: "📋",
  propose_service_request: "📝",
  propose_remote_fix: "🛠",
  confirm_action: "✅",
};

export interface ToolRun {
  name: string;
  status: ToolEvent["status"] | "running";
  ms: number | null;
}

export interface ToolActivity {
  turn: number | null;
  runs: ToolRun[];
}

/** Keep the tool calls of the latest turn (a new turn replaces the line). */
export function reduceTools(a: ToolActivity, ev: ToolEvent): ToolActivity {
  const runs = ev.turn_id === a.turn ? [...a.runs] : [];
  if (ev.status === "started") {
    runs.push({ name: ev.name, status: "running", ms: null });
  } else {
    const i = runs.findIndex((r) => r.name === ev.name && r.status === "running");
    const done: ToolRun = { name: ev.name, status: ev.status, ms: ev.ms ?? null };
    if (i >= 0) runs[i] = done;
    else runs.push(done);
  }
  return { turn: ev.turn_id, runs };
}

/** "🔎 search_knowledge 212 ms · 📡 run_diagnostics …" */
export function toolLine(a: ToolActivity): string {
  return a.runs
    .map((r) => {
      const icon = TOOL_ICON[r.name] ?? "⚙";
      const tail = r.status === "running" ? "…" : r.status === "ok" ? `${Math.round(r.ms ?? 0)} ms` : r.status;
      return `${icon} ${r.name} ${tail}`;
    })
    .join(" · ");
}
