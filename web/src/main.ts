// T14 page: mic → relay → speaker with barge-in, a status line, a raw event log, a latency
// line and an action-card stub. T15 adds Firebase sign-in; T16 builds the real panels.

import { startCapture, type Capture } from "./audio/capture";
import { RELAY_OUT_RATE } from "./audio/pcm";
import { Player } from "./audio/player";
import { EnergyVad, rms } from "./audio/vad";
import { RELAY_EVENT_TYPES, type RelayEvent } from "./protocol";
import { type Card, formatLatency, nextCard } from "./ui";
import { RelayClient } from "./ws";

const RELAY_URL = (import.meta.env.VITE_RELAY_WS_URL as string | undefined) ?? "";
const LOG_LINES = 200;

function el<K extends keyof HTMLElementTagNameMap>(tag: K, text = "", attrs: Record<string, string> = {}) {
  const node = document.createElement(tag);
  node.textContent = text;
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

function buildPage(root: HTMLElement) {
  const status = el("p", RELAY_URL ? "Ready to start." : "VITE_RELAY_WS_URL is not set in web/.env.", { id: "status" });
  // Dev only, until T15's Firebase sign-in: paste an ID token. Never in the URL, storage or logs.
  const token = el("input", "", { type: "password", placeholder: "ID token (dev only)", autocomplete: "off" });
  token.hidden = !import.meta.env.DEV;
  const start = el("button", "Start");
  const stop = el("button", "Stop");
  stop.disabled = true;
  const text = el("input", "", { placeholder: "Type instead of speaking", autocomplete: "off" });
  const send = el("button", "Send");
  const latency = el("p", "Latency: —", { id: "latency" });
  const mic = el("p", "Mic: —", { id: "mic" });
  const card = el("section", "", { id: "action-card" });
  const log = el("pre", "", { id: "log" });
  root.append(
    el("h1", "Kural"),
    status,
    el("div"),
    token,
    start,
    stop,
    el("div"),
    text,
    send,
    latency,
    mic,
    card,
    el("h2", "Events"),
    log,
  );
  return { status, token, start, stop, text, send, latency, mic, card, log };
}

type Page = ReturnType<typeof buildPage>;

function logEvent(page: Page, event: RelayEvent | { client: string }): void {
  const line = JSON.stringify(event);
  const lines = `${line.length > 300 ? `${line.slice(0, 300)}…` : line}\n${page.log.textContent ?? ""}`;
  page.log.textContent = lines.split("\n").slice(0, LOG_LINES).join("\n");
}

function renderCard(page: Page, card: Card | null, client: RelayClient): void {
  page.card.replaceChildren();
  if (card === null) return;
  const confirm = el("button", "Confirm");
  const cancel = el("button", "Cancel");
  confirm.disabled = cancel.disabled = !card.canDecide;
  confirm.onclick = () => {
    confirm.disabled = cancel.disabled = true;
    client.uiDecision(card.confirmationId, "confirm");
  };
  cancel.onclick = () => {
    confirm.disabled = cancel.disabled = true;
    client.uiDecision(card.confirmationId, "cancel");
  };
  page.card.append(
    el("strong", `${card.actionType} · ${card.status}`),
    el("p", card.readback, { class: "readback" }),
    ...(card.note ? [el("p", card.note)] : []),
    confirm,
    cancel,
  );
}

/** One session: audio contexts, relay client, VAD and mic, wired together. */
async function startSession(page: Page, idToken: string): Promise<() => Promise<void>> {
  const playback = new AudioContext({ sampleRate: RELAY_OUT_RATE });
  await playback.resume();
  let client: RelayClient | null = null;
  const player = new Player(playback, (turn, t) => client?.playbackStarted(turn, t));
  client = new RelayClient({
    url: RELAY_URL,
    player,
    onSend: (msg) => logEvent(page, { client: `sent ${JSON.stringify(msg)}` }), // never `start`
    onDiagnostic: (line) => logEvent(page, { client: line }),
  });
  const relay = client;
  const vad = new EnergyVad();
  let capture: Capture | null = null;
  let card: Card | null = null;

  for (const type of RELAY_EVENT_TYPES) relay.on(type, (e: RelayEvent) => logEvent(page, e));
  relay.on("latency", (e) => (page.latency.textContent = `Latency: ${formatLatency(e)}`));
  relay.on("action_update", (e) => {
    card = nextCard(card, e);
    renderCard(page, card, relay);
  });
  relay.on("error", (e) => (page.status.textContent = `Relay error: ${e.message}`));
  relay.on("ready", async () => {
    page.status.textContent = "Listening… speak, or type below.";
    let sent = 0;
    let peakRms = 0;
    capture = await startCapture((frame) => {
      const samples = new Int16Array(frame);
      const ev = vad.push(samples, performance.now());
      if (ev?.type === "speech_start") relay.speechStarted(ev.t);
      if (ev?.type === "speech_end") relay.speechEnded(ev.t, ev.start);
      if (ev?.type === "blip") {
        relay.blipEnded(ev.t, ev.start); // used only if the relay transcribed it
        logEvent(page, { client: `vad blip (${Math.round(ev.t - ev.start)} ms): counts only if transcribed` });
      } else if (ev) {
        logEvent(page, { client: `vad ${ev.type} at ${Math.round(ev.t)} ms (local, not sent)` });
      }
      if (relay.sendAudio(frame)) sent += 1; // silence too: the relay's turn detection needs it
      peakRms = Math.max(peakRms, rms(samples));
      if (sent % 10 === 0) {
        const db = peakRms > 0 ? Math.round(20 * Math.log10(peakRms)) : -Infinity;
        page.mic.textContent = `Mic: ${db} dBFS · ${vad.isSpeaking ? "speaking" : "silent"} · frames sent ${sent}`;
        peakRms = 0;
      }
    });
  });
  relay.onClose((_code, reason) => {
    page.status.textContent = reason;
    void cleanup();
  });

  async function cleanup(): Promise<void> {
    player.flush();
    await capture?.stop();
    capture = null;
    if (playback.state !== "closed") await playback.close();
    page.start.disabled = false;
    page.stop.disabled = true;
  }

  page.send.onclick = () => {
    relay.sendText(page.text.value);
    page.text.value = "";
  };
  page.status.textContent = "Connecting…";
  relay.connect(idToken, { ua: navigator.userAgent, lang_hint: "ta" });
  return async () => {
    relay.stop();
    await cleanup();
  };
}

function main(): void {
  const root = document.getElementById("app");
  if (!root) return;
  const page = buildPage(root);
  let stopSession: (() => Promise<void>) | null = null;
  page.start.onclick = async () => {
    const idToken = page.token.value.trim();
    if (!idToken) {
      page.status.textContent = import.meta.env.DEV
        ? "Paste an ID token first (dev only; Firebase sign-in arrives in T15)."
        : "Sign-in is not available yet (T15).";
      return;
    }
    page.start.disabled = true;
    page.stop.disabled = false;
    try {
      stopSession = await startSession(page, idToken);
    } catch (err) {
      page.status.textContent = `Could not start: ${err instanceof Error ? err.message : String(err)}`;
      page.start.disabled = false;
      page.stop.disabled = true;
    }
  };
  page.stop.onclick = async () => {
    await stopSession?.();
    stopSession = null;
  };
}

main();
