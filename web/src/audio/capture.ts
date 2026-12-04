// Microphone → capture worklet → 20 ms PCM16 16 kHz frames (docs/api.md §1).
// The stream keeps running, silence included, for the whole session: the relay's speech
// detection needs the silence after the engineer stops, and barge-in needs the mic open
// while Kural speaks. Nothing here decides when to stop sending.

import workletUrl from "./capture-worklet.ts?worker&url";

const PROCESSOR_NAME = "kural-capture"; // same as capture-worklet.ts

export interface Capture {
  stop(): Promise<void>;
}

/** Ask for the mic and start delivering frames to `onFrame` (call from a user gesture). */
export async function startCapture(onFrame: (frame: ArrayBuffer) => void): Promise<Capture> {
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
  });
  const ctx = new AudioContext(); // device rate; the worklet resamples to 16 kHz
  try {
    await ctx.audioWorklet.addModule(workletUrl);
  } catch (err) {
    stream.getTracks().forEach((t) => t.stop());
    await ctx.close();
    throw err;
  }
  const source = ctx.createMediaStreamSource(stream);
  const node = new AudioWorkletNode(ctx, PROCESSOR_NAME, { numberOfInputs: 1, numberOfOutputs: 0 });
  node.port.onmessage = (event: MessageEvent<ArrayBuffer>) => onFrame(event.data);
  source.connect(node);
  return {
    async stop() {
      node.port.onmessage = null;
      source.disconnect();
      node.disconnect();
      stream.getTracks().forEach((t) => t.stop());
      await ctx.close();
    },
  };
}
