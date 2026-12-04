// AudioWorkletProcessor: mic Float32 at the device rate → 16 kHz PCM16 LE in 20 ms frames.
// Loaded by capture.ts with `?worker&url` (Vite bundles the pcm.ts import into it).
// Each 640-byte frame goes to the main thread as a transferred ArrayBuffer.

import { Framer, Resampler, floatToPcm16 } from "./pcm";

// The AudioWorklet global scope is not in TypeScript's DOM lib.
declare const sampleRate: number;
declare class AudioWorkletProcessor {
  readonly port: MessagePort;
}
declare function registerProcessor(
  name: string,
  ctor: new () => AudioWorkletProcessor & {
    process(inputs: Float32Array[][]): boolean;
  },
): void;

export const PROCESSOR_NAME = "kural-capture";

class CaptureProcessor extends AudioWorkletProcessor {
  private readonly resampler = new Resampler(sampleRate);
  private readonly framer = new Framer();

  process(inputs: Float32Array[][]): boolean {
    const channel = inputs[0]?.[0];
    if (channel && channel.length > 0) {
      const pcm = floatToPcm16(this.resampler.process(channel));
      for (const frame of this.framer.push(pcm)) this.port.postMessage(frame, [frame]);
    }
    return true; // keep running while the node is connected
  }
}

registerProcessor(PROCESSOR_NAME, CaptureProcessor);
