// Citations panel state: the sources of the latest turn that searched, with type icons,
// language badges (a Tamil or mixed chat visibly says TA) and highlighting of the ones Kural
// mentioned.

import type { CitationItem, CitationsEvent } from "../protocol";

export interface Sources {
  turn: number | null;
  items: CitationItem[];
}

export const TYPE_ICON: Record<CitationItem["source_type"], string> = {
  sop: "📘",
  manual: "📗",
  ticket: "🎫",
  chat: "💬",
  wiki: "📖",
};

export const TYPE_LABEL: Record<CitationItem["source_type"], string> = {
  sop: "SOP",
  manual: "Manual",
  ticket: "Ticket",
  chat: "Chat",
  wiki: "Wiki",
};

export const LANG_BADGE: Record<CitationItem["lang"], string> = { en: "EN", ta: "TA", mixed: "TA + EN" };

/** A new turn's citations replace the panel; more from the same turn are added (no repeats). */
export function reduceSources(s: Sources, ev: CitationsEvent): Sources {
  const base = ev.turn_id === s.turn ? s.items : [];
  const seen = new Set(base.map((i) => i.chunk_id));
  return { turn: ev.turn_id, items: [...base, ...ev.items.filter((i) => !seen.has(i.chunk_id))] };
}

// Words Kural uses when it leans on a source ("SOP padi", "NOC chat-la", "August ticket-la")
const SPOKEN_TYPE: Record<CitationItem["source_type"], RegExp> = {
  sop: /\bsop\b|எஸ்ஓபி/i,
  manual: /\bmanual\b|மேனுவல்/i,
  ticket: /\bticket\b|டிக்கெட்/i,
  chat: /\bchat\b|சாட்/i,
  wiki: /\bwiki\b|விக்கி/i,
};

/** Did the agent mention this source: its doc ID, an ID in its title, or its type word? */
export function mentioned(item: CitationItem, spoken: string): boolean {
  if (!spoken) return false;
  const text = spoken.toUpperCase();
  if (text.includes(item.doc_id.toUpperCase())) return true;
  const ids = item.title.match(/\b[A-Z]{2,}-[A-Z0-9-]*\d[A-Z0-9-]*\b/g) ?? [];
  if (ids.some((id) => id !== item.doc_id && text.includes(id.toUpperCase()))) return true;
  return SPOKEN_TYPE[item.source_type].test(spoken);
}
