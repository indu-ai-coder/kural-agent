// Kural page (T14 audio core + T15 sign-in). A sign-in screen first, then the main screen with
// mic, typed text, a status line, a latency line, an action card and a raw event log.
// T16 builds the real panels on top of this.

import { type AuthPort, SignedOutError, type SignedInUser, firebaseAuth } from "./auth";
import { startCapture, type Capture } from "./audio/capture";
import { RELAY_OUT_RATE } from "./audio/pcm";
import { Player } from "./audio/player";
import { EnergyVad, rms } from "./audio/vad";
import { firebaseApp } from "./firebase";
import { RELAY_EVENT_TYPES, type RelayEvent } from "./protocol";
import { AuthedSession } from "./session";
import { type Card, HOW_TO_TRY, formatLatency, nextCard } from "./ui";
import { RelayClient } from "./ws";

const RELAY_URL = (import.meta.env.VITE_RELAY_WS_URL as string | undefined) ?? "";
// Dev only: the Firebase Auth emulator (never in a production build).
const AUTH_EMULATOR = import.meta.env.DEV
  ? (import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_HOST as string | undefined)
  : undefined;
const LOG_LINES = 200;

function el<K extends keyof HTMLElementTagNameMap>(tag: K, text = "", attrs: Record<string, string> = {}) {
  const node = document.createElement(tag);
  node.textContent = text;
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

function howToTry(): HTMLElement {
  const box = el("aside", "", { class: "how-to-try" });
  const list = el("ul");
  for (const line of HOW_TO_TRY.samples) list.append(el("li", line));
  box.append(
    el("h2", "How to try"),
    el("p", HOW_TO_TRY.what),
    el("p", HOW_TO_TRY.mic),
    el("p", "Say or type, for example:"),
    list,
    el("p", HOW_TO_TRY.fictional, { class: "fictional" }),
  );
  return box;
}

function buildPage(root: HTMLElement) {
  const signInMsg = el("p", "", { id: "sign-in-message", role: "status" });
  const signIn = el("button", "Sign in with Google");
  const signInScreen = el("section", "", { id: "sign-in" });
  signInScreen.append(el("h1", "Kural"), signInMsg, signIn, howToTry());

  const who = el("span", "", { id: "who" });
  const signOutBtn = el("button", "Sign out");
  const status = el("p", "", { id: "status", role: "status" });
  const start = el("button", "Start");
  const stop = el("button", "Stop");
  stop.disabled = true;
  const text = el("input", "", { placeholder: "Type instead of speaking", autocomplete: "off" });
  const send = el("button", "Send");
  send.disabled = true;
  const latency = el("p", "Latency: —", { id: "latency" });
  const mic = el("p", "Mic: —", { id: "mic" });
  const card = el("section", "", { id: "action-card" });
  const log = el("pre", "", { id: "log" });
  const header = el("header");
  header.append(el("h1", "Kural"), who, signOutBtn);
  const controls = el("div");
  controls.append(start, stop);
  const typing = el("div");
  typing.append(text, send);
  const mainScreen = el("section", "", { id: "main" });
  mainScreen.append(header, howToTry(), status, controls, typing, latency, mic, card, el("h2", "Events"), log);
  mainScreen.hidden = true;
  root.append(signInScreen, mainScreen);
  return { signInScreen, signInMsg, signIn, mainScreen, who, signOutBtn, status, start, stop, text, send, latency, mic, card, log };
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

/** Start the mic for a ready session; without a mic the session stays usable by typing. */
async function startMic(page: Page, relay: RelayClient, vad: EnergyVad): Promise<Capture | null> {
  let sent = 0;
  let peakRms = 0;
  try {
    return await startCapture((frame) => {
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
  } catch {
    page.mic.textContent = "Mic: not available. Type your questions in the text box.";
    return null;
  }
}

/** One signed-in session: playback, relay client, auth retry, VAD and mic, wired together. */
async function startSession(page: Page, auth: AuthPort, onAuthFailed: (m: string) => void) {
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
  let micTried = false;
  let card: Card | null = null;

  async function cleanup(): Promise<void> {
    player.flush();
    await capture?.stop();
    capture = null;
    if (playback.state !== "closed") await playback.close();
    page.start.disabled = false;
    page.stop.disabled = page.send.disabled = true;
  }

  const session = new AuthedSession(
    auth,
    relay,
    {
      onAuthFailed: (message) => {
        void cleanup();
        onAuthFailed(message);
      },
      onClosed: (_code, reason) => {
        page.status.textContent = reason;
        void cleanup();
      },
    },
    { ua: navigator.userAgent, lang_hint: "ta" },
  );

  for (const type of RELAY_EVENT_TYPES) relay.on(type, (e: RelayEvent) => logEvent(page, e));
  relay.on("latency", (e) => (page.latency.textContent = `Latency: ${formatLatency(e)}`));
  relay.on("action_update", (e) => {
    card = nextCard(card, e);
    renderCard(page, card, relay);
  });
  relay.on("error", (e) => (page.status.textContent = `Relay error: ${e.message}`));
  relay.on("ready", async () => {
    page.status.textContent = "Listening… speak, or type below.";
    page.send.disabled = false;
    if (micTried) return; // a 4401 retry reconnects; the mic is already running
    micTried = true;
    capture = await startMic(page, relay, vad);
  });

  page.send.onclick = () => {
    relay.sendText(page.text.value);
    page.text.value = "";
  };
  page.status.textContent = "Connecting…";
  await session.start();
  return async () => {
    session.stop();
    await cleanup();
  };
}

function main(): void {
  const root = document.getElementById("app");
  if (!root) return;
  const page = buildPage(root);
  let auth: AuthPort;
  try {
    auth = firebaseAuth(firebaseApp(), AUTH_EMULATOR);
  } catch (err) {
    page.signInMsg.textContent = `Sign-in is not configured: ${err instanceof Error ? err.message : String(err)}`;
    page.signIn.disabled = true;
    return;
  }
  let stopSession: (() => Promise<void>) | null = null;

  const show = (user: SignedInUser | null) => {
    page.signInScreen.hidden = user !== null;
    page.mainScreen.hidden = user === null;
    page.start.disabled = user === null; // Start does not exist for a signed-out user
    page.who.textContent = user ? `Signed in as ${user.label}` : ""; // screen only, never logged
  };
  auth.onChange(show);

  page.signIn.onclick = async () => {
    page.signInMsg.textContent = "";
    try {
      await auth.signIn();
    } catch (err) {
      page.signInMsg.textContent = `Sign-in did not complete (${err instanceof Error ? err.message : "cancelled"}).`;
    }
  };
  page.signOutBtn.onclick = async () => {
    await stopSession?.();
    stopSession = null;
    await auth.signOut();
  };
  page.start.onclick = async () => {
    page.start.disabled = true;
    page.stop.disabled = false;
    try {
      stopSession = await startSession(page, auth, (message) => {
        stopSession = null;
        page.signInMsg.textContent = message;
      });
    } catch (err) {
      page.status.textContent =
        err instanceof SignedOutError ? "Please sign in first." : `Could not start: ${err instanceof Error ? err.message : String(err)}`;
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
