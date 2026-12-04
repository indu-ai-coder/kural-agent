// Relay WebSocket protocol (contracts/ws-protocol.schema.json, docs/api.md §1).
// Keep in step with the schema: protocol.test.ts checks the event list against it.

export type Lang = "en" | "ta" | "tanglish";
export type Backend = "mock" | "sheets";
export type ActionType = "create_service_request" | "remote_fix" | "capture_note";
export type ActionStatus = "pending" | "committed" | "cancelled" | "expired" | "refused" | "failed";

// ---- client -> relay
export interface StartMsg {
  type: "start";
  id_token: string;
  resume_handle: string | null;
  client_info?: { ua: string; lang_hint: string };
}
export interface TextMsg {
  type: "text";
  text: string;
}
export interface VadEndMsg {
  type: "vad_end";
  t_client_ms: number;
}
export interface PlaybackStartedMsg {
  type: "playback_started";
  turn_id: number;
  t_client_ms: number;
  ttfa_ms?: number | null;
}
export interface UiDecisionMsg {
  type: "ui_decision";
  confirmation_id: string;
  decision: "confirm" | "cancel";
}
export interface StopMsg {
  type: "stop";
}
export type ClientMsg = StartMsg | TextMsg | VadEndMsg | PlaybackStartedMsg | UiDecisionMsg | StopMsg;

// ---- relay -> client
export interface ReadyEvent {
  type: "ready";
  session_id: string;
  model_id?: string;
  backends?: { sr?: Backend; stock?: Backend; netops?: "mock" };
  resume_handle?: string | null;
}
export interface TranscriptEvent {
  type: "transcript";
  turn_id: number;
  role: "user" | "agent";
  text: string;
  final: boolean;
  lang?: Lang | null;
}
export interface InterruptedEvent {
  type: "interrupted";
  turn_id: number;
}
export interface TurnCompleteEvent {
  type: "turn_complete";
  turn_id: number;
}
export interface ToolEvent {
  type: "tool";
  turn_id: number;
  name: string;
  status: "started" | "ok" | "error" | "refused";
  ms?: number | null;
  detail?: string | null;
}
export interface CitationItem {
  chunk_id: string;
  doc_id: string;
  source_type: "sop" | "manual" | "ticket" | "chat" | "wiki";
  title: string;
  lang: "en" | "ta" | "mixed";
  snippet: string;
  uri?: string | null;
  score?: number;
}
export interface CitationsEvent {
  type: "citations";
  turn_id: number;
  items: CitationItem[];
}
export interface PostCheck {
  flag: string;
  summary_en: string;
}
export interface ActionUpdateEvent {
  type: "action_update";
  confirmation_id: string;
  action_type: ActionType;
  status: ActionStatus;
  readback_text?: string | null;
  payload?: Record<string, unknown> | null;
  external_id?: string | null;
  url?: string | null;
  backend?: Backend | null;
  reason?: string | null;
  post_check?: PostCheck | null;
}
export interface LatencyHops {
  relay_first_audio_ms?: number | null;
  tool_total_ms?: number | null;
  retrieval_ms?: number | null;
  embed_ms?: number | null;
  knn_ms?: number | null;
  adapter_ms?: number | null;
}
export interface LatencyEvent {
  type: "latency";
  turn_id: number;
  ttfa_ms?: number | null;
  hops: LatencyHops;
  grounded?: boolean;
  cost_est_usd?: number | null;
  readback_matched?: boolean | null;
  readback_checks?: number;
  readback_mismatches?: number;
  readback_mismatch_rate?: number | null;
}
export interface ResumeUpdateEvent {
  type: "resume_update";
  handle: string;
}
export interface GoAwayEvent {
  type: "go_away";
  time_left_ms?: number | null;
}
export interface ReconnectingEvent {
  type: "reconnecting";
  attempt?: number;
}
export interface ErrorEvent {
  type: "error";
  code: string;
  message: string;
}
export type RelayEvent =
  | ReadyEvent
  | TranscriptEvent
  | InterruptedEvent
  | TurnCompleteEvent
  | ToolEvent
  | CitationsEvent
  | ActionUpdateEvent
  | LatencyEvent
  | ResumeUpdateEvent
  | GoAwayEvent
  | ReconnectingEvent
  | ErrorEvent;
export type RelayEventType = RelayEvent["type"];

/** Every relay → client message type; protocol.test.ts compares it with the schema. */
export const RELAY_EVENT_TYPES: readonly RelayEventType[] = [
  "ready",
  "transcript",
  "interrupted",
  "turn_complete",
  "tool",
  "citations",
  "action_update",
  "latency",
  "resume_update",
  "go_away",
  "reconnecting",
  "error",
];

/** Parse one JSON text frame into a relay event (null when it isn't one we know). */
export function parseRelayEvent(text: string): RelayEvent | null {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return null;
  }
  if (typeof data !== "object" || data === null || !("type" in data)) return null;
  const type = (data as { type: unknown }).type;
  return RELAY_EVENT_TYPES.includes(type as RelayEventType) ? (data as RelayEvent) : null;
}

/** Readable text for the relay's close codes (docs/api.md §1). */
export function closeReason(code: number): string {
  switch (code) {
    case 4000:
      return "Session ended.";
    case 4401:
      return "Sign-in failed or this page is not allowed (4401). Sign in again.";
    case 4408:
      return "The relay did not get a start message in time (4408). Press Start again.";
    case 4429:
      return "Too many requests (4429). Wait a moment, then press Start.";
    case 4500:
      return "The voice model is unavailable (4500). Try again shortly.";
    case 1000:
      return "Connection closed.";
    case 1006:
      return "Connection lost (1006). Check the network and press Start.";
    default:
      return `Connection closed (${code}).`;
  }
}
