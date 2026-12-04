// Conversation panel state: transcript bubbles per turn (partial → final), language tags,
// and an "interrupted" marker on the agent bubble that was cut off.

import type { InterruptedEvent, Lang, TranscriptEvent } from "../protocol";

export interface Bubble {
  turn: number;
  role: "user" | "agent";
  text: string;
  lang: Lang | null;
  final: boolean;
  interrupted: boolean;
}

export const LANG_LABEL: Record<Lang, string> = { ta: "TA", tanglish: "Tanglish", en: "EN" };

/** Apply a transcript or interrupted event. Partials replace the open bubble's text. */
export function reduceConversation(bubbles: Bubble[], ev: TranscriptEvent | InterruptedEvent): Bubble[] {
  const out = [...bubbles];
  if (ev.type === "interrupted") {
    for (let i = out.length - 1; i >= 0; i--) {
      const b = out[i];
      if (b && b.turn === ev.turn_id && b.role === "agent") {
        out[i] = { ...b, interrupted: true, final: true };
        return out;
      }
    }
    return out;
  }
  // the open (not final) bubble of this turn and role, if any: partials keep updating it
  let open = -1;
  for (let i = out.length - 1; i >= 0; i--) {
    const b = out[i];
    if (b && b.turn === ev.turn_id && b.role === ev.role && !b.final) {
      open = i;
      break;
    }
  }
  const bubble: Bubble = {
    turn: ev.turn_id,
    role: ev.role,
    text: ev.text,
    lang: ev.final ? (ev.lang ?? null) : null,
    final: ev.final,
    interrupted: false,
  };
  if (open >= 0) out[open] = bubble;
  else if (!sameAsLastFinal(out, bubble)) out.push(bubble);
  return out;
}

/** The relay may repeat a final it already sent (a typed turn's echo); don't show it twice. */
function sameAsLastFinal(out: Bubble[], b: Bubble): boolean {
  const last = [...out].reverse().find((x) => x.turn === b.turn && x.role === b.role);
  return Boolean(last && last.final && b.final && last.text === b.text);
}

/** Everything the agent said in a turn (for highlighting the sources it used). */
export function agentText(bubbles: Bubble[], turn: number | null): string {
  return bubbles
    .filter((b) => b.role === "agent" && b.turn === turn)
    .map((b) => b.text)
    .join(" ");
}
