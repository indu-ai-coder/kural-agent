import { describe, expect, it } from "vitest";

import type { RelayEvent } from "./protocol";
import { type PlayerPort, RelayClient, type WebSocketLike } from "./ws";

class FakeSocket implements WebSocketLike {
  binaryType: BinaryType = "blob";
  readyState = 0;
  onopen: ((ev: Event) => unknown) | null = null;
  onmessage: ((ev: MessageEvent) => unknown) | null = null;
  onclose: ((ev: CloseEvent) => unknown) | null = null;
  onerror: ((ev: Event) => unknown) | null = null;
  sent: (string | ArrayBuffer)[] = [];
  send(data: string | ArrayBuffer): void {
    this.sent.push(data);
  }
  close(): void {
    this.readyState = 3;
  }
  open(): void {
    this.readyState = 1;
    this.onopen?.({} as Event);
  }
  relay(event: RelayEvent | ArrayBuffer): void {
    const data = event instanceof ArrayBuffer ? event : JSON.stringify(event);
    this.onmessage?.({ data } as MessageEvent);
  }
  json(): Record<string, unknown>[] {
    return this.sent.filter((d) => typeof d === "string").map((d) => JSON.parse(d) as Record<string, unknown>);
  }
  audioSent(): number {
    return this.sent.filter((d) => d instanceof ArrayBuffer).length;
  }
}

class FakePlayer implements PlayerPort {
  chunks: number[] = [];
  interrupted: number[] = [];
  enqueue(_pcm: ArrayBuffer, turnId: number): void {
    this.chunks.push(turnId);
  }
  interrupt(turnId: number): void {
    this.interrupted.push(turnId);
  }
}

function setup() {
  const socket = new FakeSocket();
  const player = new FakePlayer();
  const client = new RelayClient({ url: "ws://relay/ws", player, createSocket: () => socket, now: () => 1000 });
  return { socket, player, client };
}

const frame = () => new ArrayBuffer(640);

describe("RelayClient", () => {
  it("sends start first with the token and resume handle, and no audio before ready", () => {
    const { socket, client } = setup();
    client.connect("secret-token");
    expect(client.sendAudio(frame())).toBe(false); // not even open yet
    socket.open();
    expect(socket.json()[0]).toEqual({ type: "start", id_token: "secret-token", resume_handle: null });
    expect(client.sendAudio(frame())).toBe(false); // open, but no `ready` yet
    expect(socket.audioSent()).toBe(0);
    socket.relay({ type: "ready", session_id: "s1", resume_handle: "h-1" });
    expect(client.sendAudio(frame())).toBe(true);
    expect(socket.audioSent()).toBe(1);
    expect(client.framesDroppedBeforeReady).toBe(2);
    expect(client.resumeHandle).toBe("h-1");
    // the token is not kept: not in the client's state, and the onopen closure is gone
    expect(JSON.stringify({ ...client, ws: null })).not.toContain("secret-token");
    expect(socket.onopen).toBeNull();
  });

  it("keeps the latest resume handle and reuses it on the next start", () => {
    const { socket, client } = setup();
    client.connect("t");
    socket.open();
    socket.relay({ type: "ready", session_id: "s1" });
    socket.relay({ type: "resume_update", handle: "h-7" });
    expect(client.resumeHandle).toBe("h-7");
    const next = new FakeSocket();
    const again = new RelayClient({ url: "x", player: new FakePlayer(), createSocket: () => next });
    again.resumeHandle = client.resumeHandle;
    again.connect("t");
    next.open();
    expect(next.json()[0]?.["resume_handle"]).toBe("h-7");
  });

  it("dispatches typed events and routes model audio to the current turn", () => {
    const { socket, player, client } = setup();
    const seen: string[] = [];
    client.on("latency", (e) => seen.push(`latency ${e.turn_id} ${e.ttfa_ms}`));
    client.on("transcript", (e) => seen.push(`${e.role} ${e.text}`));
    client.connect("t");
    socket.open();
    socket.relay({ type: "ready", session_id: "s1" });
    socket.relay({ type: "transcript", turn_id: 2, role: "user", text: "LOS", final: true });
    socket.relay(new ArrayBuffer(480));
    socket.relay({ type: "latency", turn_id: 2, ttfa_ms: 840, hops: {} });
    expect(player.chunks).toEqual([2]);
    expect(seen).toEqual(["user LOS", "latency 2 840"]);
  });

  it("interrupted → the player is interrupted before any listener runs", () => {
    const { socket, player, client } = setup();
    const order: string[] = [];
    client.on("interrupted", () => order.push(`listener sees ${player.interrupted.length}`));
    client.connect("t");
    socket.open();
    socket.relay({ type: "interrupted", turn_id: 4 });
    expect(player.interrupted).toEqual([4]);
    expect(order).toEqual(["listener sees 1"]);
  });

  it("sends vad_end and playback_started once per turn, with the client TTFA", () => {
    const { socket, client } = setup();
    client.connect("t");
    socket.open();
    socket.relay({ type: "ready", session_id: "s1" });
    client.speechEnded(900); // a pause mid-sentence...
    client.speechEnded(1160); // ...then the real end of speech
    client.playbackStarted(1, 2000);
    client.playbackStarted(1, 2300); // a second part of the same reply
    client.speechEnded(5000);
    client.playbackStarted(2, 5700);
    const msgs = socket.json().slice(1); // after `start`
    expect(msgs).toEqual([
      { type: "vad_end", t_client_ms: 1160 },
      { type: "playback_started", turn_id: 1, t_client_ms: 2000, ttfa_ms: 840 },
      { type: "vad_end", t_client_ms: 5000 },
      { type: "playback_started", turn_id: 2, t_client_ms: 5700, ttfa_ms: 700 },
    ]);
  });

  it("a blip the relay never transcribed does not shorten the TTFA (T14 live turn 4)", () => {
    const socket = new FakeSocket();
    let clock = 0;
    const client = new RelayClient({ url: "x", player: new FakePlayer(), createSocket: () => socket, now: () => clock });
    client.connect("t");
    socket.open();
    socket.relay({ type: "ready", session_id: "s1" });
    client.speechStarted(75_146); // "SBC 88107"
    clock = 76_500;
    socket.relay({ type: "transcript", turn_id: 4, role: "user", text: "SBC 88107", final: false });
    client.speechEnded(77_766);
    client.speechStarted(83_276); // a cough while tools run: never transcribed
    client.speechEnded(83_456);
    clock = 84_190;
    socket.relay({ type: "transcript", turn_id: 4, role: "user", text: "SBC 88107", final: true });
    client.playbackStarted(4, 84_202);
    expect(socket.json().slice(1)).toEqual([
      { type: "vad_end", t_client_ms: 77_766 },
      { type: "playback_started", turn_id: 4, t_client_ms: 84_202, ttfa_ms: 6436 },
    ]);
  });

  it("with no transcript to go by, the latest segment counts", () => {
    const { socket, client } = setup();
    client.connect("t");
    socket.open();
    client.speechStarted(100);
    client.speechEnded(500);
    client.playbackStarted(1, 1500);
    expect(socket.json().at(-1)).toEqual({ type: "playback_started", turn_id: 1, t_client_ms: 1500, ttfa_ms: 1000 });
  });

  it("a typed turn has no vad_end; its TTFA counts from sending the text", () => {
    const { socket, client } = setup(); // now() = 1000
    client.connect("t");
    socket.open();
    socket.relay({ type: "ready", session_id: "s1" });
    client.sendText("SVC-88107 status?");
    client.playbackStarted(1, 1900);
    expect(socket.json().slice(1)).toEqual([
      { type: "text", text: "SVC-88107 status?" },
      { type: "playback_started", turn_id: 1, t_client_ms: 1900, ttfa_ms: 900 },
    ]);
  });

  it("reports close codes as readable errors", () => {
    const { socket, client } = setup();
    const closed: string[] = [];
    client.onClose((code, reason) => closed.push(`${code}: ${reason}`));
    client.connect("t");
    socket.onclose?.({ code: 4401 } as CloseEvent);
    expect(client.status).toBe("closed");
    expect(closed[0]).toMatch(/^4401: Sign-in failed/);
  });

  it("onSend sees what the client sends, but never the start message with the token", () => {
    const socket = new FakeSocket();
    const seen: string[] = [];
    const client = new RelayClient({
      url: "x",
      player: new FakePlayer(),
      createSocket: () => socket,
      onSend: (msg) => seen.push(msg.type),
    });
    client.connect("secret-token");
    socket.open();
    client.sendText("hi");
    expect(seen).toEqual(["text"]);
  });

  it("ui_decision and stop go out as JSON", () => {
    const { socket, client } = setup();
    client.connect("t");
    socket.open();
    client.uiDecision("ca_AAAAAAAAAAAA", "confirm");
    client.stop();
    expect(socket.json().slice(1)).toEqual([
      { type: "ui_decision", confirmation_id: "ca_AAAAAAAAAAAA", decision: "confirm" },
      { type: "stop" },
    ]);
  });
});
