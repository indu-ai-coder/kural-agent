// The main screen: a fixed skeleton built once, with one render function per panel.
// Panels have fixed heights and scroll inside, so streaming text and audio never move the page.

import type { LatencyEvent } from "../protocol";
import { ACTION_LABEL, type Card, outcomeLine } from "./action-card";
import { LANG_BADGE, TYPE_ICON, TYPE_LABEL, type Sources, mentioned } from "./citations";
import { type Bubble, LANG_LABEL } from "./conversation";
import { hopLines, p50, seconds, speed } from "./latency";
import { PILL_TEXT, type StatusState, type ToolActivity, toolLine } from "./status";

export function el<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  text = "",
  attrs: Record<string, string> = {},
): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  node.textContent = text;
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

/** Fictional operator shown in the header and on the sign-in screen (no real company names). */
export const OPERATOR = "Thendral Connect · Field Assist";

export type Decide = (confirmationId: string, decision: "confirm" | "cancel") => void;

export interface MainView {
  root: HTMLElement;
  mic: HTMLButtonElement;
  ptt: HTMLInputElement;
  end: HTMLButtonElement;
  text: HTMLInputElement;
  send: HTMLButtonElement;
  who: HTMLElement;
  signOut: HTMLButtonElement;
  note: HTMLElement;
  micLevel: HTMLElement;
  log: HTMLElement;
  renderStatus(s: StatusState): void;
  renderTools(a: ToolActivity): void;
  renderConversation(bubbles: Bubble[]): void;
  renderSources(s: Sources, spoken: string): void;
  renderCard(card: Card | null, decide: Decide): void;
  renderLatency(rows: LatencyEvent[]): void;
}

/** Build the main screen (the How-to-try box is passed in, shared with the sign-in screen). */
export function buildMain(howToTry: HTMLElement): MainView {
  const root = el("section", "", { id: "main", class: "main" });

  // header: logo + wordmark, visited service, status pill, model and backend, mic controls, user
  const logo = el("img", "", { src: "/kural-mark.svg", alt: "", class: "logo", width: "44", height: "44" });
  const title = el("h1", "Kural");
  const words = el("div", "", { class: "wordmark" });
  words.append(title, el("span", OPERATOR, { class: "operator" }));
  const visit = el("span", "", { class: "visit" });
  visit.hidden = true;
  const pillText = el("span", PILL_TEXT.idle);
  const pill = el("span", "", { class: "pill pill-idle", role: "status", "aria-live": "polite" });
  pill.append(el("span", "", { class: "dot", "aria-hidden": "true" }), pillText);
  const model = el("span", "", { class: "meta" });
  const backend = el("span", "", { class: "badge" });
  const mic = el("button", "🎙 Start", { class: "mic", "aria-label": "Start talking to Kural" });
  const ptt = el("input", "", { type: "checkbox", id: "ptt" });
  const pttLabel = el("label", " Push-to-talk", { for: "ptt", class: "ptt" });
  pttLabel.prepend(ptt);
  const end = el("button", "End", { class: "end" });
  end.hidden = true;
  const who = el("span", "", { class: "who" });
  const signOut = el("button", "Sign out", { class: "link" });
  const header = el("header", "", { class: "bar" });
  const brand = el("div", "", { class: "brand" });
  brand.append(logo, words, visit, pill);
  const sys = el("div", "", { class: "sys" });
  sys.append(model, backend);
  const controls = el("div", "", { class: "controls" });
  controls.append(mic, pttLabel, end);
  const user = el("div", "", { class: "user" });
  user.append(who, signOut);
  header.append(brand, sys, controls, user);

  const note = el("p", "", { class: "note", role: "status" });

  // left: conversation (with an empty state before the first turn), tool line, typed input
  const convo = el("ol", "", { class: "convo", "aria-label": "Conversation" });
  const convoWrap = el("div", "", { class: "convo-wrap" });
  convoWrap.append(convo, emptyState());
  const tools = el("p", "", { class: "tools", "aria-label": "Tool activity" });
  const text = el("input", "", { placeholder: "Type instead…", autocomplete: "off", "aria-label": "Type a question" });
  const send = el("button", "Send");
  send.disabled = true;
  const typing = el("form", "", { class: "typing" });
  typing.append(text, send);
  typing.onsubmit = (e) => e.preventDefault();
  const left = el("section", "", { class: "col left" });
  left.append(el("h2", "Conversation"), convoWrap, tools, typing);

  // right: action card, sources, latency
  const card = el("section", "", { class: "card-slot", "aria-label": "Action" });
  const sourcesTitle = el("h2", "Sources");
  const sources = el("ul", "", { class: "sources" });
  const chips = el("div", "", { class: "chips" });
  const p50Line = el("p", "", { class: "p50" });
  const hops = el("ul", "", { class: "hops" });
  const latency = el("section", "", { class: "latency" });
  latency.append(el("h2", "Latency"), chips, p50Line, hops);
  const right = el("section", "", { class: "col right" });
  const sourcesWrap = el("section", "", { class: "sources-wrap" });
  sourcesWrap.append(sourcesTitle, sources);
  right.append(card, sourcesWrap, latency);

  const grid = el("div", "", { class: "grid" });
  grid.append(left, right);

  const micLevel = el("p", "Mic: —", { class: "mic-level" });
  const log = el("pre", "", { class: "log" });
  const debug = el("details", "", { class: "debug" });
  debug.append(el("summary", "Debug (raw events)"), micLevel, log);

  const help = el("details", "", { class: "help-wrap" });
  help.open = true;
  help.append(el("summary", "How to try"), howToTry);

  const footer = el("footer", "Thendral Connect is a fictional operator. All services, tickets and people are demo data.", { class: "foot" });
  root.append(header, note, grid, help, debug, footer);

  let selectedTurn: number | null = null;

  const view: MainView = {
    root, mic, ptt, end, text, send, who, signOut, note, micLevel, log,
    renderStatus(s) {
      pillText.textContent = PILL_TEXT[s.pill];
      pill.className = `pill pill-${s.pill}`;
      visit.textContent = s.serviceId ? `Visit ${s.serviceId}` : "";
      visit.hidden = !s.serviceId;
      model.textContent = s.modelId ? `Live model ${s.modelId} · native audio` : "";
      model.title = model.textContent; // the header may cut it short on narrow screens
      backend.textContent = s.backend ?? "";
      backend.hidden = !s.backend;
    },
    renderTools(a) {
      tools.textContent = toolLine(a) || " ";
    },
    renderConversation(bubbles) {
      const nearBottom = convo.scrollHeight - convo.scrollTop - convo.clientHeight < 60;
      convo.replaceChildren(...bubbles.map(bubbleView));
      convoWrap.classList.toggle("has-turns", bubbles.length > 0);
      if (nearBottom) convo.scrollTop = convo.scrollHeight;
    },
    renderSources(s, spoken) {
      sourcesTitle.textContent = s.items.length > 0 ? `Sources · ${s.items.length}` : "Sources";
      sources.replaceChildren(...s.items.map((item) => {
        const li = el("li", "", { class: `source${mentioned(item, spoken) ? " used" : ""}` });
        const head = el("div", "", { class: "source-head" });
        head.append(
          el("span", `${TYPE_ICON[item.source_type]} ${TYPE_LABEL[item.source_type]}`, { class: "type" }),
          el("span", LANG_BADGE[item.lang], { class: `lang lang-${item.lang}` }),
        );
        li.append(head, el("strong", item.title), el("p", item.snippet, { class: "snippet" }), el("code", item.chunk_id));
        return li;
      }));
    },
    renderCard(c, decide) {
      card.replaceChildren();
      if (c === null) {
        // keep the slot's space so a new card does not push the sources down mid-answer
        card.className = "card-slot card-none";
        card.append(
          el("p", "No action pending", { class: "card-empty-title" }),
          el("p", "Service requests and remote fixes appear here. Nothing changes until you confirm.", { class: "card-note" }),
        );
        return;
      }
      card.className = `card-slot card-${c.status}`;
      const head = el("div", "", { class: "card-head" });
      head.append(el("strong", ACTION_LABEL[c.actionType]), el("span", c.status.toUpperCase(), { class: `state state-${c.status}` }));
      card.append(head, el("p", c.readback, { class: "readback" }));
      const outcome = outcomeLine(c);
      if (outcome) {
        const line = el("p", "", { class: `outcome${c.verified === false ? " bad" : " good"}` });
        if (c.url) line.append(el("a", outcome, { href: c.url, target: "_blank", rel: "noopener" }));
        else line.textContent = outcome;
        card.append(line);
      }
      if (c.note) card.append(el("p", c.note, { class: "card-note" }));
      if (c.canDecide) {
        const confirm = el("button", "Confirm", { class: "confirm" });
        const cancel = el("button", "Cancel");
        confirm.onclick = () => {
          confirm.disabled = cancel.disabled = true;
          decide(c.confirmationId, "confirm");
        };
        cancel.onclick = () => {
          confirm.disabled = cancel.disabled = true;
          decide(c.confirmationId, "cancel");
        };
        const row = el("div", "", { class: "card-buttons" });
        row.append(confirm, cancel);
        card.append(row);
      }
    },
    renderLatency(rows) {
      chips.replaceChildren(...rows.map((r) => {
        const chip = el("button", `T${r.turn_id} · ${seconds(r.ttfa_ms)}`, { class: `chip ${speed(r.ttfa_ms)}` });
        if (r.turn_id === selectedTurn) chip.classList.add("selected");
        chip.onclick = () => {
          selectedTurn = selectedTurn === r.turn_id ? null : r.turn_id;
          view.renderLatency(rows);
        };
        return chip;
      }));
      if (rows.length > 0) chips.scrollLeft = chips.scrollWidth;
      const median = p50(rows);
      p50Line.textContent = median === null ? "Tap a turn for hop times" : `p50 ${seconds(median)} · tap a turn for hop times`;
      const row = rows.find((r) => r.turn_id === selectedTurn);
      hops.replaceChildren(...(row ? hopLines(row).map((l) => el("li", l)) : []));
    },
  };
  view.renderConversation([]);
  view.renderCard(null, () => undefined);
  return view;
}

/** Shown in the conversation panel until the first bubble arrives. */
function emptyState(): HTMLElement {
  const box = el("div", "", { class: "empty" });
  box.append(
    el("img", "", { src: "/kural-mark.svg", alt: "", class: "empty-mark", width: "56", height: "56" }),
    el("p", "Press Start and speak, or type below", { class: "empty-title" }),
    el("p", "Ask in Tamil, Tanglish or English. Kural answers aloud, shows its sources, and asks before it changes anything.", { class: "empty-sub" }),
  );
  return box;
}

function bubbleView(b: Bubble): HTMLLIElement {
  const li = el("li", "", { class: `bubble ${b.role}${b.final ? "" : " partial"}` });
  const tag = el("span", b.lang ? LANG_LABEL[b.lang] : b.role === "user" ? "…" : "", { class: "tag" });
  li.append(tag, el("span", b.text, { class: "text" }));
  if (b.interrupted) li.append(el("span", "— interrupted by engineer", { class: "interrupted" }));
  return li;
}
