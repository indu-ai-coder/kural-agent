"""Spoken-confirmation token check (contracts/data-models.md §4). Deterministic; no LLM.

Normalise (NFC, casefold), split on whitespace and punctuation (never a `\\b` regex: it cuts
Tamil words at vowel signs), drop neutral phrases ("problem illa" means "go ahead"), then
pass only with at least one affirmation and no negation left.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

_SPLIT = re.compile(r"[\s\.,!?;:'\"()\-]+")

AFFIRMATIONS = frozenset({
    "sari", "seri", "sariyaa", "aamaa", "aama", "aamam", "ok", "okay", "okey", "confirm",
    "confirmed", "yes", "yeah", "podunga", "podu", "pannunga", "pannu", "done", "go",
    "சரி", "ஆமா", "ஆமாம்", "ஓகே", "பண்ணுங்க", "போடுங்க",
    "correct", "கரெக்ட்",  # decision 54 (T15 live: "கரெக்ட்." was a natural yes)
    # decision 61: English yes-words as speech recognition writes them in Tamil script (T18)
    "எஸ்", "யெஸ்", "யா", "கன்ஃபார்ம்", "கன்பார்ம்", "கன்ஃபார்ம்ட்", "டன்", "ஓக்கே", "பண்ணலாம்",
})  # fmt: skip
NEGATIONS = frozenset({
    "venam", "vendam", "vendaam", "venaam", "illa", "illai", "no", "nope", "wait", "cancel",
    "stop", "hold", "வேண்டாம்", "வேணாம்", "இல்லை", "இல்ல", "நில்லு",
    # decision 54: with "correct" a yes, "not correct" / "wrong" must refuse
    "not", "wrong", "incorrect", "தப்பு", "தவறு",
    # decision 61: Tamil-script forms of the English negations
    "நோ", "வெயிட்", "கேன்சல்", "ஸ்டாப்", "நாட்", "ராங்", "இன்கரெக்ட்",
})  # fmt: skip
NEUTRAL_PHRASES = (
    "problem illa", "problem illai", "prachanai illa", "parava illa", "paravaillai",
    "no problem", "பிரச்சனை இல்ல", "பிரச்சனை இல்லை", "பரவாயில்ல", "பரவாயில்லை",
)  # fmt: skip


@dataclass(frozen=True)
class TokenCheck:
    passed: bool
    reason: str | None = None  # "negation" | "no_explicit_confirmation" when not passed


def tokens(text: str) -> list[str]:
    """NFC + casefold, split on whitespace/punctuation, empty pieces dropped."""
    norm = unicodedata.normalize("NFC", text).casefold()
    return [t for t in _SPLIT.split(norm) if t]


_NEUTRAL = sorted((tokens(p) for p in NEUTRAL_PHRASES), key=len, reverse=True)


def _drop_neutral(toks: list[str]) -> list[str]:
    """Remove neutral phrases as token sequences (longest first)."""
    out: list[str] = []
    i = 0
    while i < len(toks):
        hit = next((n for n in _NEUTRAL if toks[i : i + len(n)] == n), None)
        if hit:
            i += len(hit)
            continue
        out.append(toks[i])
        i += 1
    return out


def check(transcript: str) -> TokenCheck:
    """Pass = an affirmation token and no negation token (after neutral phrases are removed)."""
    toks = _drop_neutral(tokens(transcript or ""))
    if any(t in NEGATIONS for t in toks):
        return TokenCheck(False, "negation")
    if not any(t in AFFIRMATIONS for t in toks):
        return TokenCheck(False, "no_explicit_confirmation")
    return TokenCheck(True)
