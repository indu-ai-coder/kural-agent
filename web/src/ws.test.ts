import { describe, expect, it } from "vitest";

import { EnergyVad, VAD } from "./audio/vad";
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

  it("VAD + client: one vad_end per turn, at the end of the sentence, not a blip during tools", () => {
    const socket = new FakeSocket();
    let clock = 0;
    const client = new RelayClient({ url: "x", player: new FakePlayer(), createSocket: () => socket, now: () => clock });
    client.connect("t");
    socket.open();
    socket.relay({ type: "ready", session_id: "s1" });
    const vad = new EnergyVad();
    const quiet = new Int16Array(320);
    const loud = Int16Array.from({ length: 320 }, (_, i) => Math.round(0.2 * 0x7fff * Math.sin(i / 3)));
    let t = 0;
    const play = (frame: Int16Array, n: number) => {
      for (let i = 0; i < n; i++) {
        t += VAD.FRAME_MS;
        const ev = vad.push(frame, t);
        if (ev?.type === "speech_start") client.speechStarted(ev.t);
        if (ev?.type === "speech_end") client.speechEnded(ev.t, ev.start);
        if (ev?.type === "blip") client.blipEnded(ev.t, ev.start);
      }
    };
    play(quiet, 25); // 0.5 s room
    play(loud, 130); // the sentence: 2.6 s, ends at 3100 ms
    clock = 3100;
    play(quiet, 150); // tools run for 3 s...
    play(loud, 9); // ...a 180 ms cough (the turn-4 blip)
    play(quiet, 60);
    client.playbackStarted(4, 9500);
    const sent = socket.json().slice(1);
    expect(sent.filter((m) => m["type"] === "vad_end")).toEqual([{ type: "vad_end", t_client_ms: 3100 }]);
    expect(sent.at(-1)).toEqual({ type: "playback_started", turn_id: 4, t_client_ms: 9500, ttfa_ms: 6400 });
  });

  it("a short word the relay transcribed still gives a TTFA (T14 live turn 12: 'Stop.' = 140 ms)", () => {
    const socket = new FakeSocket();
    let clock = 0;
    const client = new RelayClient({ url: "x", player: new FakePlayer(), createSocket: () => socket, now: () => clock });
    client.connect("t");
    socket.open();
    socket.relay({ type: "ready", session_id: "s1" });
    client.speechStarted(169_551);
    client.blipEnded(169_691, 169_551); // through echo cancellation while Kural spoke
    clock = 170_000;
    socket.relay({ type: "transcript", turn_id: 12, role: "user", text: "ஸ்டாப்.", final: false });
    client.playbackStarted(12, 171_698);
    expect(socket.json().slice(1)).toEqual([
      { type: "vad_end", t_client_ms: 169_691 },
      { type: "playback_started", turn_id: 12, t_client_ms: 171_698, ttfa_ms: 2007 },
    ]);
  });

  it("logs how long the barge-in flush took after interrupted", () => {
    const socket = new FakeSocket();
    const lines: string[] = [];
    let clock = 1000;
    const slowPlayer: PlayerPort = { enqueue: () => undefined, interrupt: () => void (clock += 3) };
    const client = new RelayClient({
      url: "x",
      player: slowPlayer,
      createSocket: () => socket,
      now: () => clock,
      onDiagnostic: (line) => lines.push(line),
    });
    client.connect("t");
    socket.open();
    socket.relay({ type: "interrupted", turn_id: 2 });
    expect(lines).toEqual(["barge-in: turn 2 playback flushed 3 ms after interrupted"]);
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
