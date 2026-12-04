import { describe, expect, it } from "vitest";

import { floatToPcm16 } from "./pcm";
import { type AudioBufferLike, type AudioContextLike, Player, START_LEAD_S, type SourceLike } from "./player";

class FakeSource implements SourceLike {
  buffer: AudioBufferLike | null = null;
  onended: ((ev: Event) => unknown) | null = null;
  startedAt: number | null = null;
  stopped = false;
  connect(): unknown {
    return undefined;
  }
  start(when: number): void {
    this.startedAt = when;
  }
  stop(): void {
    if (this.stopped) throw new Error("already stopped");
    this.stopped = true;
  }
}

class FakeContext implements AudioContextLike {
  currentTime = 10;
  outputLatency = 0.02;
  destination = {};
  sources: FakeSource[] = [];
  createBuffer(_channels: number, length: number, sampleRate: number): AudioBufferLike {
    return { duration: length / sampleRate, copyToChannel: () => undefined };
  }
  createBufferSource(): SourceLike {
    const s = new FakeSource();
    this.sources.push(s);
    return s;
  }
}

/** `ms` of 24 kHz PCM16 silence. */
const chunk = (ms: number) => floatToPcm16(new Float32Array((24_000 * ms) / 1000)).buffer as ArrayBuffer;

describe("Player", () => {
  it("schedules chunks back to back after a small lead", () => {
    const ctx = new FakeContext();
    const player = new Player(ctx);
    player.enqueue(chunk(100), 1);
    player.enqueue(chunk(100), 1);
    const [a, b] = ctx.sources;
    expect(a?.startedAt).toBeCloseTo(10 + START_LEAD_S, 6);
    expect(b?.startedAt).toBeCloseTo(10 + START_LEAD_S + 0.1, 6);
    expect(player.queued).toBe(2);
  });

  it("flush() stops every scheduled source at once and empties the queue", () => {
    const ctx = new FakeContext();
    const player = new Player(ctx);
    for (let i = 0; i < 5; i++) player.enqueue(chunk(200), 1);
    const t0 = performance.now();
    player.flush();
    expect(performance.now() - t0).toBeLessThan(100);
    expect(ctx.sources.every((s) => s.stopped)).toBe(true);
    expect(player.queued).toBe(0);
    player.flush(); // flushing twice is harmless
    player.enqueue(chunk(100), 2); // after a flush, playback starts fresh
    expect(ctx.sources.at(-1)?.startedAt).toBeCloseTo(10 + START_LEAD_S, 6);
  });

  it("drops late audio of an interrupted turn but plays the next turn", () => {
    const ctx = new FakeContext();
    const player = new Player(ctx);
    player.enqueue(chunk(100), 3);
    player.interrupt(3);
    player.enqueue(chunk(100), 3); // still in flight when the interruption arrived
    expect(ctx.sources).toHaveLength(1);
    player.enqueue(chunk(100), 4);
    expect(ctx.sources).toHaveLength(2);
  });

  it("tells the page when playback starts and when it stops (drained or flushed)", () => {
    const ctx = new FakeContext();
    const player = new Player(ctx);
    const changes: boolean[] = [];
    player.onPlayingChange = (p) => changes.push(p);
    player.enqueue(chunk(100), 1);
    player.enqueue(chunk(100), 1);
    expect(player.playing).toBe(true);
    ctx.sources[0]?.onended?.({} as Event);
    ctx.sources[1]?.onended?.({} as Event); // drained
    player.enqueue(chunk(100), 2);
    player.flush();
    expect(changes).toEqual([true, false, true, false]);
  });

  it("reports the first chunk of each turn once, at the time it becomes audible", () => {
    const ctx = new FakeContext();
    const reports: [number, number][] = [];
    const player = new Player(ctx, (turn, t) => reports.push([turn, t]), () => 5000);
    player.enqueue(chunk(100), 1);
    player.enqueue(chunk(100), 1);
    player.enqueue(chunk(100), 2);
    expect(reports.map(([turn]) => turn)).toEqual([1, 2]);
    expect(reports[0]?.[1]).toBeCloseTo(5000 + (START_LEAD_S + 0.02) * 1000, 3); // lead + latency
  });
});
