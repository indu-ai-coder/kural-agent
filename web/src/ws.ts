// Relay WebSocket client (docs/api.md §1).
// - `start` first; no audio frames before `ready`.
// - Binary frames from the relay are model audio for the current turn → player.
// - `interrupted` → the player stops at once and drops late audio of that turn.
// - Once per turn, when the reply's first chunk plays: `vad_end` (the end of the engineer's
//   speech, decided only now because the engineer may pause mid-sentence) and then
//   `playback_started` with the client TTFA. T13's latency event reports it back.
// The ID token is sent once in `start` and not kept anywhere.

import type { ClientMsg, RelayEvent, RelayEventType } from "./protocol";
import { closeReason, parseRelayEvent } from "./protocol";

export interface WebSocketLike {
  binaryType: BinaryType;
  readonly readyState: number;
  onopen: ((ev: Event) => unknown) | null;
  onmessage: ((ev: MessageEvent) => unknown) | null;
  onclose: ((ev: CloseEvent) => unknown) | null;
  onerror: ((ev: Event) => unknown) | null;
  send(data: string | ArrayBuffer): void;
  close(code?: number, reason?: string): void;
}

/** What the client needs from the player. */
export interface PlayerPort {
  enqueue(pcm: ArrayBuffer, turnId: number): void;
  interrupt(turnId: number): void;
}

export type ClientStatus = "idle" | "connecting" | "ready" | "closed";
type Handler<T extends RelayEventType> = (event: Extract<RelayEvent, { type: T }>) => void;

const OPEN = 1; // WebSocket.OPEN (not defined in node tests)

export interface RelayClientOptions {
  url: string;
  player: PlayerPort;
  createSocket?: (url: string) => WebSocketLike;
  now?: () => number;
  /** Sees every JSON message the client sends except `start` (which carries the token). */
  onSend?: (msg: Exclude<ClientMsg, { type: "start" }>) => void;
  /** Client-side measurements for the event log (e.g. barge-in flush time). */
  onDiagnostic?: (line: string) => void;
}

export class RelayClient {
  status: ClientStatus = "idle";
  /** Latest session-resumption handle (from `ready` or `resume_update`). */
  resumeHandle: string | null = null;
  /** Highest turn id seen; model audio belongs to it. */
  turnId = 0;
  framesDroppedBeforeReady = 0;

  private ws: WebSocketLike | null = null;
  private readonly handlers = new Map<RelayEventType, Set<(e: RelayEvent) => void>>();
  private readonly closeHandlers = new Set<(code: number, reason: string) => void>();
  private readonly createSocket: (url: string) => WebSocketLike;
  private readonly now: () => number;
  /** Speech segments since the last reply (client clock). */
  private segments: { start: number; end: number; blip: boolean }[] = [];
  private speechStartMs: number | null = null;
  /** When the relay last sent a partial user transcript: the server heard speech then. */
  private lastHeardMs: number | null = null;
  private pendingTextAtMs: number | null = null;
  private readonly playbackSent = new Set<number>();

  constructor(private readonly opts: RelayClientOptions) {
    this.createSocket = opts.createSocket ?? ((url) => new WebSocket(url));
    this.now = opts.now ?? (() => performance.now());
  }

  /** Subscribe to one relay event type; returns an unsubscribe function. */
  on<T extends RelayEventType>(type: T, handler: Handler<T>): () => void {
    const set = this.handlers.get(type) ?? new Set();
    set.add(handler as (e: RelayEvent) => void);
    this.handlers.set(type, set);
    return () => set.delete(handler as (e: RelayEvent) => void);
  }

  onClose(handler: (code: number, reason: string) => void): () => void {
    this.closeHandlers.add(handler);
    return () => this.closeHandlers.delete(handler);
  }

  /** Open the socket and send `start` (the token is used here only, never stored). */
  connect(idToken: string, clientInfo?: { ua: string; lang_hint: string }): void {
    const ws = this.createSocket(this.opts.url);
    ws.binaryType = "arraybuffer";
    this.ws = ws;
    this.status = "connecting";
    ws.onopen = () => {
      const start: ClientMsg = {
        type: "start",
        id_token: idToken,
        resume_handle: this.resumeHandle,
        ...(clientInfo ? { client_info: clientInfo } : {}),
      };
      ws.send(JSON.stringify(start));
      ws.onopen = null; // drop the closure that holds the token
    };
    ws.onmessage = (ev: MessageEvent) => this.onMessage(ev.data);
    ws.onclose = (ev: CloseEvent) => {
      this.status = "closed";
      this.ws = null;
      for (const h of this.closeHandlers) h(ev.code, closeReason(ev.code));
    };
    ws.onerror = () => undefined; // the close event that follows carries the code
  }

  /** One 20 ms mic frame; dropped (false) until the relay says `ready`. */
  sendAudio(frame: ArrayBuffer): boolean {
    if (this.status !== "ready" || !this.isOpen()) {
      this.framesDroppedBeforeReady += this.status === "ready" ? 0 : 1;
      return false;
    }
    this.ws?.send(frame);
    return true;
  }

  /** Typed fallback: starts a user turn; TTFA for it counts from now. */
  sendText(text: string): void {
    if (!text.trim()) return;
    this.pendingTextAtMs = this.now();
    this.segments = [];
    this.send({ type: "text", text });
  }

  /** The client VAD heard speech begin. */
  speechStarted(tClientMs: number): void {
    this.speechStartMs = tClientMs;
  }

  /**
   * The client VAD saw a real speech segment end (blips under VAD.MIN_SEGMENT_MS never get
   * here); it is judged when the reply starts.
   */
  speechEnded(tClientMs: number, startMs?: number): void {
    this.segments.push({ start: startMs ?? this.speechStartMs ?? tClientMs, end: tClientMs, blip: false });
    this.speechStartMs = null;
    this.pendingTextAtMs = null;
  }

  /**
   * A segment shorter than VAD.MIN_SEGMENT_MS: kept only as a last resort. A word said over
   * Kural ("Stop.") can measure ~140 ms through echo cancellation and still be the turn.
   */
  blipEnded(tClientMs: number, startMs: number): void {
    this.segments.push({ start: startMs, end: tClientMs, blip: true });
    this.speechStartMs = null;
  }

  /**
   * The end of the speech this reply answers, in order of preference:
   * 1. the latest real segment the relay heard (a partial user transcript arrived after it
   *    began): a cough while waiting is never transcribed, so it can't shorten the TTFA;
   * 2. the latest blip the relay heard (a short word like "Stop." said over Kural);
   * 3. the latest real segment.
   */
  private turnSpeechEnd(): number | null {
    const heard = (s: { start: number }) => this.lastHeardMs !== null && s.start <= this.lastHeardMs;
    const real = this.segments.filter((s) => !s.blip);
    const pick = real.filter(heard).at(-1) ?? this.segments.filter((s) => s.blip && heard(s)).at(-1) ?? real.at(-1);
    return pick?.end ?? null;
  }

  /** The player started the first chunk of `turnId`: send vad_end + playback_started once. */
  playbackStarted(turnId: number, tClientMs: number): void {
    if (this.playbackSent.has(turnId)) return;
    this.playbackSent.add(turnId);
    const speechEnd = this.turnSpeechEnd();
    const userEnd = speechEnd ?? this.pendingTextAtMs;
    if (speechEnd !== null) this.send({ type: "vad_end", t_client_ms: round(speechEnd) });
    const ttfa = userEnd !== null && tClientMs >= userEnd ? round(tClientMs - userEnd) : null;
    this.send({ type: "playback_started", turn_id: turnId, t_client_ms: round(tClientMs), ttfa_ms: ttfa });
    this.segments = [];
    this.pendingTextAtMs = null;
  }

  /** A tap on the action card (the relay runs it through the same guard). */
  uiDecision(confirmationId: string, decision: "confirm" | "cancel"): void {
    this.send({ type: "ui_decision", confirmation_id: confirmationId, decision });
  }

  /** Ask the relay to end the session (it closes with 4000). */
  stop(): void {
    this.send({ type: "stop" });
  }

  private isOpen(): boolean {
    return this.ws !== null && this.ws.readyState === OPEN;
  }

  private send(msg: Exclude<ClientMsg, { type: "start" }>): void {
    if (!this.isOpen()) return;
    this.ws?.send(JSON.stringify(msg));
    this.opts.onSend?.(msg);
  }

  private onMessage(data: unknown): void {
    const receivedAt = this.now();
    if (data instanceof ArrayBuffer) {
      this.opts.player.enqueue(data, this.turnId);
      return;
    }
    if (typeof data !== "string") return;
    const event = parseRelayEvent(data);
    if (event === null) return;
    if ("turn_id" in event) this.turnId = Math.max(this.turnId, event.turn_id);
    if (event.type === "transcript" && event.role === "user" && !event.final) {
      this.lastHeardMs = this.now(); // partials stream while the engineer speaks
    }
    if (event.type === "ready") {
      this.status = "ready";
      if (event.resume_handle) this.resumeHandle = event.resume_handle;
    } else if (event.type === "resume_update") {
      this.resumeHandle = event.handle;
    } else if (event.type === "interrupted") {
      this.opts.player.interrupt(event.turn_id); // first, before any listener runs
      const flushMs = round(this.now() - receivedAt);
      this.opts.onDiagnostic?.(`barge-in: turn ${event.turn_id} playback flushed ${flushMs} ms after interrupted`);
    }
    for (const h of this.handlers.get(event.type) ?? []) h(event);
  }
}

function round(ms: number): number {
  return Math.round(ms * 10) / 10;
}
