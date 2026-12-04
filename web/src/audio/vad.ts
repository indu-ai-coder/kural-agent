// Client energy VAD: marks the end of the engineer's speech for TTFA (docs/api.md §1).
// It never gates the mic (frames keep flowing); the relay's own speech detection decides the
// turn. `t_client_ms` is the end of the last speech frame on the performance.now() clock.

/** Every VAD threshold, in one place. RMS is of samples scaled to [-1, 1]. */
export const VAD = {
  /** Frame length the VAD expects (the capture frames). */
  FRAME_MS: 20,
  /** Below this RMS a frame is never speech (about -34 dBFS). */
  MIN_SPEECH_RMS: 0.02,
  /** A frame is speech when its RMS is this many times the running noise floor. */
  NOISE_FACTOR: 3,
  /** Speech must last this long before speech_start (ignores clicks and taps). */
  START_MS: 100,
  /**
   * A whole segment shorter than this is a blip (a cough, a click, noise while tools run),
   * not the engineer's sentence: it never produces speech_end. "Hello." was 350 ms live.
   */
  MIN_SEGMENT_MS: 250,
  /** Silence this long after speech ends the utterance. */
  HANGOVER_MS: 500,
  /** How fast the noise floor follows non-speech frames (0..1). */
  NOISE_ADAPT: 0.05,
  /**
   * How fast it creeps up during speech: a steady hum (a van engine) stops counting as speech
   * after ~6 s, while 10 s of real speech lifts the floor only ~22% of the speech level.
   */
  NOISE_ADAPT_IN_SPEECH: 0.0005,
  /** Starting noise floor before any frame has been seen. */
  INITIAL_NOISE_RMS: 0.005,
} as const;

export type VadEvent =
  | { type: "speech_start"; t: number }
  | { type: "speech_end"; t: number; start: number }
  | { type: "blip"; t: number; start: number };

/** RMS of PCM16 samples, scaled to [0, 1]. */
export function rms(samples: Int16Array): number {
  if (samples.length === 0) return 0;
  let sum = 0;
  for (const s of samples) sum += (s / 0x8000) ** 2;
  return Math.sqrt(sum / samples.length);
}

export class EnergyVad {
  private noise: number = VAD.INITIAL_NOISE_RMS;
  private speaking = false;
  private speechRunMs = 0;
  private silenceRunMs = 0;
  private lastSpeechEnd = 0;
  private segmentStart = 0;

  /** Feed one frame; `t` is performance.now() when it arrived (its end). */
  push(frame: Int16Array, t: number): VadEvent | null {
    const level = rms(frame);
    const isSpeech = level >= Math.max(VAD.MIN_SPEECH_RMS, this.noise * VAD.NOISE_FACTOR);
    const rate = isSpeech ? VAD.NOISE_ADAPT_IN_SPEECH : VAD.NOISE_ADAPT;
    this.noise += (level - this.noise) * rate;
    return this.speaking ? this.whileSpeaking(isSpeech, t) : this.whileSilent(isSpeech, t);
  }

  get isSpeaking(): boolean {
    return this.speaking;
  }

  private whileSilent(isSpeech: boolean, t: number): VadEvent | null {
    this.speechRunMs = isSpeech ? this.speechRunMs + VAD.FRAME_MS : 0;
    if (this.speechRunMs < VAD.START_MS) return null;
    this.speaking = true;
    this.silenceRunMs = 0;
    this.lastSpeechEnd = t;
    this.segmentStart = t - this.speechRunMs;
    return { type: "speech_start", t: this.segmentStart };
  }

  private whileSpeaking(isSpeech: boolean, t: number): VadEvent | null {
    if (isSpeech) {
      this.silenceRunMs = 0;
      this.lastSpeechEnd = t;
      return null;
    }
    this.silenceRunMs += VAD.FRAME_MS;
    if (this.silenceRunMs < VAD.HANGOVER_MS) return null;
    this.speaking = false;
    this.speechRunMs = 0;
    const segment = { t: this.lastSpeechEnd, start: this.segmentStart }; // when speech stopped
    if (segment.t - segment.start < VAD.MIN_SEGMENT_MS) return { type: "blip", ...segment };
    return { type: "speech_end", ...segment };
  }
}
