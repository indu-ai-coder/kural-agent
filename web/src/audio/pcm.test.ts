import { describe, expect, it } from "vitest";

import { FRAME_BYTES, Framer, Resampler, floatToPcm16, pcm16ToFloat } from "./pcm";

describe("Resampler", () => {
  it("turns 48 kHz into 16 kHz (1/3 of the samples) across worklet blocks", () => {
    const r = new Resampler(48_000);
    let total = 0;
    for (let b = 0; b < 375; b++) total += r.process(new Float32Array(128)).length; // 1 s
    expect(Math.abs(total - 16_000)).toBeLessThanOrEqual(1);
  });

  it("handles 44.1 kHz too", () => {
    const r = new Resampler(44_100);
    let total = 0;
    for (let b = 0; b < 1000; b++) total += r.process(new Float32Array(441)).length; // 10 s
    expect(Math.abs(total - 160_000)).toBeLessThanOrEqual(1);
  });

  it("interpolates values and is seamless across block boundaries", () => {
    const ramp = Float32Array.from({ length: 30 }, (_, i) => i / 100);
    const whole = new Resampler(48_000).process(ramp);
    const split = new Resampler(48_000);
    const parts = [...split.process(ramp.slice(0, 7)), ...split.process(ramp.slice(7))];
    expect(parts.length).toBe(whole.length);
    parts.forEach((v, i) => expect(v).toBeCloseTo(whole[i] ?? NaN, 6));
    expect(whole[1]).toBeCloseTo(0.03, 6); // sample 3 of the ramp
  });

  it("refuses to upsample", () => {
    expect(() => new Resampler(8_000)).toThrow();
  });
});

describe("floatToPcm16", () => {
  it("clamps and scales to the int16 range", () => {
    const view = new DataView(floatToPcm16(Float32Array.from([0, 1, -1, 2, -3, 0.5])).buffer);
    const ints = [0, 1, 2, 3, 4, 5].map((i) => view.getInt16(i * 2, true));
    expect(ints).toEqual([0, 32767, -32768, 32767, -32768, 16384]);
  });

  it("writes little-endian byte order", () => {
    const bytes = floatToPcm16(Float32Array.from([1]));
    expect([bytes[0], bytes[1]]).toEqual([0xff, 0x7f]); // 32767 = 0x7fff, low byte first
    const neg = floatToPcm16(Float32Array.from([-1]));
    expect([neg[0], neg[1]]).toEqual([0x00, 0x80]); // -32768 = 0x8000
  });

  it("round-trips through pcm16ToFloat", () => {
    const back = pcm16ToFloat(floatToPcm16(Float32Array.from([0.25, -0.5])).buffer as ArrayBuffer);
    expect(back[0]).toBeCloseTo(0.25, 3);
    expect(back[1]).toBeCloseTo(-0.5, 3);
  });
});

describe("Framer", () => {
  it("hands out exact 20 ms frames (640 bytes) and keeps the remainder", () => {
    const f = new Framer();
    expect(FRAME_BYTES).toBe(640);
    expect(f.push(new Uint8Array(600))).toHaveLength(0);
    const frames = f.push(new Uint8Array(700)); // 1300 bytes in total
    expect(frames).toHaveLength(2);
    frames.forEach((fr) => expect(fr.byteLength).toBe(640));
    expect(f.push(new Uint8Array(620))).toHaveLength(1); // 20 left + 620
  });
});
