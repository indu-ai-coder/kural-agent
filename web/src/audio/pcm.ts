// Pure audio helpers shared by the capture worklet, the player and the tests.
// Mic audio goes to the relay as PCM16 LE mono 16 kHz in 20 ms frames (docs/api.md §1).

export const RELAY_IN_RATE = 16_000;
export const RELAY_OUT_RATE = 24_000;
export const FRAME_MS = 20;
export const FRAME_SAMPLES = (RELAY_IN_RATE * FRAME_MS) / 1000; // 320
export const FRAME_BYTES = FRAME_SAMPLES * 2; // 640

/**
 * Streaming linear-interpolation downsampler (device rate → 16 kHz).
 * Keeps its fractional position and the samples it still needs between blocks, so feeding
 * 128-sample worklet blocks gives the same output as one long buffer.
 */
export class Resampler {
  private readonly step: number;
  private pos = 0; // fractional read position in `tail + input`
  private tail = new Float32Array(0);

  constructor(inRate: number, outRate: number = RELAY_IN_RATE) {
    if (inRate <= 0 || outRate <= 0 || outRate > inRate) {
      throw new Error(`can only downsample: ${inRate} → ${outRate}`);
    }
    this.step = inRate / outRate;
  }

  process(input: Float32Array): Float32Array {
    const buf = new Float32Array(this.tail.length + input.length);
    buf.set(this.tail, 0);
    buf.set(input, this.tail.length);
    const out: number[] = [];
    let pos = this.pos;
    while (pos + 1 < buf.length) {
      const i = Math.floor(pos);
      const frac = pos - i;
      const a = buf[i] ?? 0;
      const b = buf[i + 1] ?? 0;
      out.push(a + (b - a) * frac);
      pos += this.step;
    }
    const keepFrom = Math.min(Math.floor(pos), buf.length);
    this.tail = buf.slice(keepFrom);
    this.pos = pos - keepFrom;
    return Float32Array.from(out);
  }
}

/** Float32 [-1, 1] → PCM16 little-endian bytes (clamped; -1 → -32768, 1 → 32767). */
export function floatToPcm16(samples: Float32Array): Uint8Array {
  const bytes = new Uint8Array(samples.length * 2);
  const view = new DataView(bytes.buffer);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i] ?? 0));
    view.setInt16(i * 2, Math.round(s < 0 ? s * 0x8000 : s * 0x7fff), true);
  }
  return bytes;
}

/** PCM16 little-endian bytes → Float32 [-1, 1) (for playback and the VAD). */
export function pcm16ToFloat(bytes: ArrayBuffer): Float32Array {
  const view = new DataView(bytes);
  const out = new Float32Array(Math.floor(bytes.byteLength / 2));
  for (let i = 0; i < out.length; i++) out[i] = view.getInt16(i * 2, true) / 0x8000;
  return out;
}

/** Collects PCM16 bytes and hands out exact 20 ms frames (640 bytes). */
export class Framer {
  private pending = new Uint8Array(0);

  constructor(private readonly frameBytes: number = FRAME_BYTES) {}

  push(bytes: Uint8Array): ArrayBuffer[] {
    const all = new Uint8Array(this.pending.length + bytes.length);
    all.set(this.pending, 0);
    all.set(bytes, this.pending.length);
    const frames: ArrayBuffer[] = [];
    let at = 0;
    for (; at + this.frameBytes <= all.length; at += this.frameBytes) {
      frames.push(all.slice(at, at + this.frameBytes).buffer);
    }
    this.pending = all.slice(at);
    return frames;
  }
}
