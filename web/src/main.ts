// Kural page: sign-in screen (T15), then the demo-grade main screen (T16): header with status
// pill and mic button, conversation, tool activity, sources, action card, latency strip,
// typed fallback, and a collapsed Debug log. Audio core from T14.

import "./styles.css";

import { type AuthPort, SignedOutError, type SignedInUser, firebaseAuth } from "./auth";
import { startCapture, type Capture } from "./audio/capture";
import { RELAY_OUT_RATE } from "./audio/pcm";
import { Player } from "./audio/player";
import { EnergyVad, rms } from "./audio/vad";
import { firebaseApp } from "./firebase";
import { RELAY_EVENT_TYPES, type LatencyEvent, type RelayEvent } from "./protocol";
import { AuthedSession } from "./session";
import { HOW_TO_TRY } from "./ui";
import { type Card, nextCard } from "./ui/action-card";
import { type Sources, reduceSources } from "./ui/citations";
import { type Bubble, agentText, reduceConversation } from "./ui/conversation";
import { reduceLatency } from "./ui/latency";
import { type MainView, OPERATOR, buildMain, el } from "./ui/layout";
import { type StatusState, type ToolActivity, initialStatus, reduceStatus, reduceTools, withPlayback } from "./ui/status";
import { RelayClient } from "./ws";

const RELAY_URL = (import.meta.env.VITE_RELAY_WS_URL as string | undefined) ?? "";
// Dev only: the Firebase Auth emulator (never in a production build).
const AUTH_EMULATOR = import.meta.env.DEV
  ? (import.meta.env.VITE_FIREBASE_AUTH_EMULATOR_HOST as string | undefined)
  : undefined;
const LOG_LINES = 200;

function howToTry(): HTMLElement {
  const box = el("aside", "", { class: "how-to-try" });
  const list = el("ul");
  for (const line of HOW_TO_TRY.samples) list.append(el("li", line));
  box.append(
    el("h2", "How to try"),
    el("p", HOW_TO_TRY.what),
    el("p", HOW_TO_TRY.mic),
    el("p", "Say or type, for example:", { class: "try-lead" }),
    list,
    el("p", HOW_TO_TRY.fictional, { class: "fictional" }),
  );
  return box;
}

/** Sign-in card: logo, operator, one-line value statement, the Google button. */
function signInCard(signIn: HTMLButtonElement, message: HTMLElement): HTMLElement {
  const card = el("div", "", { class: "signin-card" });
  card.append(
    el("img", "", {
      src: "/kural-logo.svg",
      alt: "Kural: குரல் · voice for field engineers",
      class: "signin-logo",
      width: "420",
      height: "96",
    }),
    el("h1", "Kural sign-in", { class: "visually-hidden" }),
    el("p", OPERATOR, { class: "operator" }),
    el("p", "Ask in Tamil, Tanglish or English: hear the fix, see the source, raise the ticket, hands-free.", { class: "lead" }),
    signIn,
    message,
  );
  return card;
}

/** Everything the panels show, rebuilt from relay events. */
interface UiState {
  status: StatusState;
  tools: ToolActivity;
  bubbles: Bubble[];
  sources: Sources;
  card: Card | null;
  latency: LatencyEvent[];
}

const freshState = (): UiState => ({
  status: initialStatus(),
  tools: { turn: null, runs: [] },
  bubbles: [],
  sources: { turn: null, items: [] },
  card: null,
  latency: [],
});

function logLine(view: MainView, entry: RelayEvent | { client: string }): void {
  const line = JSON.stringify(entry);
  const lines = `${line.length > 300 ? `${line.slice(0, 300)}…` : line}\n${view.log.textContent ?? ""}`;
  view.log.textContent = lines.split("\n").slice(0, LOG_LINES).join("\n");
}

/** Mic → VAD → relay. Push-to-talk sends silence while the button is up (keeps the stream). */
async function startMic(view: MainView, relay: RelayClient, talking: () => boolean): Promise<Capture | null> {
  const vad = new EnergyVad();
  let sent = 0;
  let peakRms = 0;
  try {
    return await startCapture((raw) => {
      const frame = talking() ? raw : new ArrayBuffer(raw.byteLength);
      const samples = new Int16Array(frame);
      const ev = vad.push(samples, performance.now());
      if (ev?.type === "speech_start") relay.speechStarted(ev.t);
      if (ev?.type === "speech_end") relay.speechEnded(ev.t, ev.start);
      if (ev?.type === "blip") relay.blipEnded(ev.t, ev.start); // used only if transcribed
      if (ev) logLine(view, { client: `vad ${ev.type} at ${Math.round(ev.t)} ms (local, not sent)` });
      if (relay.sendAudio(frame)) sent += 1; // silence too: the relay's turn detection needs it
      peakRms = Math.max(peakRms, rms(samples));
      if (sent % 10 === 0) {
        const db = peakRms > 0 ? Math.round(20 * Math.log10(peakRms)) : -Infinity;
        view.micLevel.textContent = `Mic: ${db} dBFS · ${vad.isSpeaking ? "speaking" : "silent"} · frames sent ${sent}`;
        peakRms = 0;
      }
    });
  } catch {
    view.note.textContent = "No microphone available: type your questions in the box below.";
    return null;
  }
}

/** One signed-in session wired to the panels; returns its stop function. */
async function startSession(view: MainView, auth: AuthPort, pttHeld: () => boolean, onAuthFailed: (m: string) => void) {
  const state = freshState();
  const playback = new AudioContext({ sampleRate: RELAY_OUT_RATE });
  await playback.resume();
  let client: RelayClient | null = null;
  const player = new Player(playback, (turn, t) => client?.playbackStarted(turn, t));
  client = new RelayClient({
    url: RELAY_URL,
    player,
    onSend: (msg) => logLine(view, { client: `sent ${JSON.stringify(msg)}` }), // never `start`
    onDiagnostic: (line) => logLine(view, { client: line }),
  });
  const relay = client;
  let capture: Capture | null = null;
  let micTried = false;
  const decide = (id: string, d: "confirm" | "cancel") => relay.uiDecision(id, d);
  const renderAll = () => {
    view.renderStatus(state.status);
    view.renderTools(state.tools);
    view.renderConversation(state.bubbles);
    view.renderSources(state.sources, agentText(state.bubbles, state.sources.turn));
    view.renderCard(state.card, decide);
    view.renderLatency(state.latency);
  };
  renderAll();
  player.onPlayingChange = (playing) => {
    state.status = withPlayback(state.status, playing);
    view.renderStatus(state.status);
  };

  async function cleanup(pill: "ended" | "idle"): Promise<void> {
    player.flush();
    await capture?.stop();
    capture = null;
    if (playback.state !== "closed") await playback.close();
    state.status = { ...state.status, pill };
    view.renderStatus(state.status);
    view.send.disabled = true;
    setMic(view, "idle");
  }

  const session = new AuthedSession(
    auth,
    relay,
    {
      onAuthFailed: (message) => {
        void cleanup("idle");
        onAuthFailed(message);
      },
      onClosed: (_code, reason) => {
        view.note.textContent = reason;
        void cleanup("ended");
      },
    },
    { ua: navigator.userAgent, lang_hint: "ta" },
  );

  for (const type of RELAY_EVENT_TYPES) {
    relay.on(type, (e: RelayEvent) => {
      logLine(view, e);
      state.status = reduceStatus(state.status, e, player.playing);
      view.renderStatus(state.status);
    });
  }
  relay.on("transcript", (e) => {
    state.bubbles = reduceConversation(state.bubbles, e);
    view.renderConversation(state.bubbles);
    if (e.role === "agent") view.renderSources(state.sources, agentText(state.bubbles, state.sources.turn));
  });
  relay.on("interrupted", (e) => {
    state.bubbles = reduceConversation(state.bubbles, e);
    view.renderConversation(state.bubbles);
  });
  relay.on("tool", (e) => {
    state.tools = reduceTools(state.tools, e);
    view.renderTools(state.tools);
  });
  relay.on("citations", (e) => {
    state.sources = reduceSources(state.sources, e);
    view.renderSources(state.sources, agentText(state.bubbles, state.sources.turn));
  });
  relay.on("action_update", (e) => {
    state.card = nextCard(state.card, e);
    view.renderCard(state.card, decide);
  });
  relay.on("latency", (e) => {
    state.latency = reduceLatency(state.latency, e);
    view.renderLatency(state.latency);
  });
  relay.on("error", (e) => (view.note.textContent = `Relay error: ${e.message}`));
  relay.on("ready", async () => {
    view.note.textContent = "Listening… speak, or type below.";
    view.send.disabled = false;
    if (micTried) return; // a 4401 retry reconnects; the mic is already running
    micTried = true;
    capture = await startMic(view, relay, () => !view.ptt.checked || pttHeld());
  });

  view.send.onclick = () => {
    relay.sendText(view.text.value);
    view.text.value = "";
  };
  state.status = { ...state.status, pill: "connecting" };
  view.renderStatus(state.status);
  await session.start();
  return async () => {
    session.stop();
    await cleanup("ended");
  };
}

type MicState = "idle" | "live" | "ptt" | "talking";

function setMic(view: MainView, s: MicState): void {
  const label: Record<MicState, string> = { idle: "🎙 Start", live: "■ Stop", ptt: "🎙 Hold to talk", talking: "🎙 Talking…" };
  const spoken: Record<MicState, string> = {
    idle: "Start talking to Kural",
    live: "Stop the session",
    ptt: "Hold to talk to Kural",
    talking: "Talking: release when done",
  };
  view.mic.textContent = label[s];
  view.mic.setAttribute("aria-label", spoken[s]);
  view.mic.classList.toggle("live", s === "live" || s === "talking");
  view.mic.dataset["state"] = s;
  view.end.hidden = s === "idle";
}

function main(): void {
  const root = document.getElementById("app");
  if (!root) return;
  const signInMsg = el("p", "", { role: "status" });
  const signIn = el("button", "Sign in with Google", { class: "google" });
  const signInScreen = el("section", "", { id: "sign-in" });
  signInScreen.append(signInCard(signIn, signInMsg), howToTry());
  const view = buildMain(howToTry());
  view.root.hidden = true;
  root.append(signInScreen, view.root);

  let auth: AuthPort;
  try {
    auth = firebaseAuth(firebaseApp(), AUTH_EMULATOR);
  } catch (err) {
    signInMsg.textContent = `Sign-in is not configured: ${err instanceof Error ? err.message : String(err)}`;
    signIn.disabled = true;
    return;
  }
  let stopSession: (() => Promise<void>) | null = null;
  let held = false;

  const stop = async () => {
    await stopSession?.();
    stopSession = null;
    setMic(view, "idle");
  };
  const show = (user: SignedInUser | null) => {
    signInScreen.hidden = user !== null;
    view.root.hidden = user === null;
    view.mic.disabled = user === null; // no session without a signed-in user
    view.who.textContent = user ? `Signed in as ${user.label}` : ""; // screen only, never logged
  };
  auth.onChange(show);
  setMic(view, "idle");

  signIn.onclick = async () => {
    signInMsg.textContent = "";
    try {
      await auth.signIn();
    } catch (err) {
      signInMsg.textContent = `Sign-in did not complete (${err instanceof Error ? err.message : "cancelled"}).`;
    }
  };
  view.signOut.onclick = async () => {
    await stop();
    await auth.signOut();
  };
  view.end.onclick = () => void stop();
  view.ptt.onchange = () => {
    if (stopSession) setMic(view, view.ptt.checked ? "ptt" : "live");
  };
  view.mic.onpointerdown = () => {
    if (stopSession && view.ptt.checked) {
      held = true;
      setMic(view, "talking");
    }
  };
  const release = () => {
    if (held) {
      held = false;
      setMic(view, "ptt");
    }
  };
  view.mic.onpointerup = release;
  view.mic.onpointerleave = release;
  view.mic.onclick = async () => {
    if (stopSession) {
      if (!view.ptt.checked) await stop(); // tap to stop; in push-to-talk the button is held instead
      return;
    }
    view.mic.disabled = true;
    view.note.textContent = "";
    try {
      stopSession = await startSession(view, auth, () => held, (message) => {
        stopSession = null;
        signInMsg.textContent = message;
      });
      setMic(view, view.ptt.checked ? "ptt" : "live");
    } catch (err) {
      view.note.textContent =
        err instanceof SignedOutError ? "Please sign in first." : `Could not start: ${err instanceof Error ? err.message : String(err)}`;
      setMic(view, "idle");
    } finally {
      view.mic.disabled = false;
    }
  };
}

main();
