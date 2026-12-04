import { describe, expect, it } from "vitest";

import { EnergyVad, VAD, rms } from "./vad";

const N = 320; // 20 ms at 16 kHz

function tone(amplitude: number): Int16Array {
  return Int16Array.from({ length: N }, (_, i) => Math.round(amplitude * 0x7fff * Math.sin(i / 3)));
}

/** Feed frames 20 ms apart starting at t0; return the events with their frame times. */
function feed(vad: EnergyVad, frames: Int16Array[], t0 = 0) {
  return frames
    .map((f, i) => vad.push(f, t0 + (i + 1) * VAD.FRAME_MS))
    .filter((e) => e !== null);
}

const silence = (n: number) => Array.from({ length: n }, () => new Int16Array(N));
const speech = (n: number, amp = 0.2) => Array.from({ length: n }, () => tone(amp));

describe("rms", () => {
  it("is 0 for silence and about A/√2 for a sine of amplitude A", () => {
    expect(rms(new Int16Array(N))).toBe(0);
    expect(rms(tone(0.5))).toBeCloseTo(0.5 / Math.SQRT2, 1);
  });
});

describe("EnergyVad", () => {
  it("needs START_MS of speech before speech_start", () => {
    const vad = new EnergyVad();
    const short = feed(vad, [...silence(10), ...speech(VAD.START_MS / VAD.FRAME_MS - 1), ...silence(5)]);
    expect(short).toEqual([]); // a 80 ms blip is not speech
  });

  it("emits speech_end after HANGOVER_MS, timed at the last speech frame", () => {
    const vad = new EnergyVad();
    const frames = [...silence(10), ...speech(50), ...silence(VAD.HANGOVER_MS / VAD.FRAME_MS + 2)];
    const events = feed(vad, frames);
    expect(events.map((e) => e.type)).toEqual(["speech_start", "speech_end"]);
    const lastSpeechFrameT = (10 + 50) * VAD.FRAME_MS; // frame 60 ends at 1200 ms
    expect(events[1]?.t).toBe(lastSpeechFrameT);
    expect(events[0]?.t).toBe(10 * VAD.FRAME_MS); // the first speech frame spans 200–220 ms
  });

  it("a segment shorter than MIN_SEGMENT_MS is a blip, not speech_end (T14 live: 83276→83456)", () => {
    const vad = new EnergyVad();
    const blipFrames = VAD.MIN_SEGMENT_MS / VAD.FRAME_MS - 3; // 200 ms of sound
    const events = feed(vad, [...silence(10), ...speech(blipFrames), ...silence(40)]);
    expect(events.map((e) => e.type)).toEqual(["speech_start", "blip"]);
    const real = feed(new EnergyVad(), [...silence(10), ...speech(15), ...silence(40)]); // 300 ms
    expect(real.map((e) => e.type)).toEqual(["speech_start", "speech_end"]);
    expect(real[1]).toMatchObject({ start: 200, t: 500 });
  });

  it("a pause shorter than the hangover does not end the utterance", () => {
    const vad = new EnergyVad();
    const pause = silence(VAD.HANGOVER_MS / VAD.FRAME_MS - 3);
    const events = feed(vad, [...silence(5), ...speech(20), ...pause, ...speech(20), ...silence(40)]);
    expect(events.map((e) => e.type)).toEqual(["speech_start", "speech_end"]);
  });

  it("quiet frames below MIN_SPEECH_RMS are never speech", () => {
    const vad = new EnergyVad();
    expect(feed(vad, speech(100, VAD.MIN_SPEECH_RMS))).toEqual([]); // rms ≈ 0.014 < 0.02
  });

  it("adapts to steady background noise: the same level stops counting as speech", () => {
    const vad = new EnergyVad();
    const hum = speech(500, 0.03); // 10 s of a steady hum just above the absolute floor
    const events = feed(vad, hum);
    // it starts once, then the noise floor catches up and it ends: no endless "speech"
    expect(events.map((e) => e.type)).toEqual(["speech_start", "speech_end"]);
    expect(vad.isSpeaking).toBe(false);
    // ...and real speech over that hum still counts
    const after = feed(vad, [...speech(30, 0.3), ...silence(30)], 10_000);
    expect(after.map((e) => e.type)).toEqual(["speech_start", "speech_end"]);
  });
});
