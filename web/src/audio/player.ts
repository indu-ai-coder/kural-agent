// Model audio player: 24 kHz PCM16 LE chunks queued back to back on one AudioContext.
// flush() stops every scheduled buffer at once (barge-in); audio still arriving for an
// interrupted turn is dropped. The first chunk of each turn is reported with the
// performance.now() time it starts playing (for `playback_started`, docs/api.md §1).

import { RELAY_OUT_RATE, pcm16ToFloat } from "./pcm";

/** Small lead so the first buffer is never scheduled in the past. */
export const START_LEAD_S = 0.03;

export interface SourceLike {
  buffer: AudioBufferLike | null;
  onended: ((ev: Event) => unknown) | null;
  connect(destination: unknown): unknown;
  start(when: number): void;
  stop(): void;
}
export interface AudioBufferLike {
  readonly duration: number;
  copyToChannel(source: Float32Array<ArrayBuffer>, channel: number): void;
}
/** The part of AudioContext the player uses (a fake in tests). */
export interface AudioContextLike {
  readonly currentTime: number;
  readonly outputLatency?: number;
  readonly destination: unknown;
  createBuffer(channels: number, length: number, sampleRate: number): AudioBufferLike;
  createBufferSource(): SourceLike;
}

export type FirstPlay = (turnId: number, tClientMs: number) => void;

export class Player {
  private readonly sources = new Set<SourceLike>();
  private nextStart = 0;
  private readonly reported = new Set<number>();
  private readonly muted = new Set<number>();
  /** Called when playback starts (true) and when everything has played or was flushed (false). */
  onPlayingChange: ((playing: boolean) => void) | null = null;

  constructor(
    private readonly ctx: AudioContextLike,
    private readonly onFirstPlay: FirstPlay = () => undefined,
    private readonly now: () => number = () => performance.now(),
  ) {}

  /** Queue one chunk of model audio for `turnId`; dropped if that turn was interrupted. */
  enqueue(pcm: ArrayBuffer, turnId: number): void {
    if (this.muted.has(turnId) || pcm.byteLength < 2) return;
    const samples = pcm16ToFloat(pcm);
    const buffer = this.ctx.createBuffer(1, samples.length, RELAY_OUT_RATE);
    buffer.copyToChannel(samples as Float32Array<ArrayBuffer>, 0);
    const source = this.ctx.createBufferSource();
    source.buffer = buffer;
    source.connect(this.ctx.destination);
    const startAt = Math.max(this.ctx.currentTime + START_LEAD_S, this.nextStart);
    source.onended = () => {
      this.sources.delete(source);
      if (this.sources.size === 0) this.onPlayingChange?.(false);
    };
    source.start(startAt);
    this.sources.add(source);
    if (this.sources.size === 1) this.onPlayingChange?.(true);
    this.nextStart = startAt + buffer.duration;
    if (!this.reported.has(turnId)) {
      this.reported.add(turnId);
      const untilAudible = startAt - this.ctx.currentTime + (this.ctx.outputLatency ?? 0);
      this.onFirstPlay(turnId, this.now() + untilAudible * 1000);
    }
  }

  /** Stop everything now (synchronous: well within 100 ms of `interrupted`). */
  flush(): void {
    for (const source of this.sources) {
      source.onended = null;
      try {
        source.stop();
      } catch {
        // already stopped or never started: nothing to do
      }
    }
    const wasPlaying = this.sources.size > 0;
    this.sources.clear();
    this.nextStart = 0;
    if (wasPlaying) this.onPlayingChange?.(false);
  }

  /** Barge-in: stop playback and drop any late audio of this turn. */
  interrupt(turnId: number): void {
    this.muted.add(turnId);
    this.flush();
  }

  get playing(): boolean {
    return this.sources.size > 0;
  }

  get queued(): number {
    return this.sources.size;
  }
}
