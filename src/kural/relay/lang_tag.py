"""Deterministic language tag for final transcripts (contracts/data-models.md §6). No LLM.

- `ta`: at least half of the letters are Tamil script (U+0B80–U+0BFF).
- `tanglish`: some Tamil script mixed with Latin, or Latin-only text with a romanised-Tamil word.
- `en`: otherwise. Empty text → None.
"""

from __future__ import annotations

import re

from kural.shared.models import LangTag

TANGLISH_WORDS = frozenset(
    "romba enna irukka irukku aaguthu pannanum pannunga podunga sari seri illa venam konjam "
    "epdi enga inga theriyuma sollunga aamaa varudhu maathu".split()
)
_TAMIL = re.compile(r"[஀-௿]")
_LATIN = re.compile(r"[A-Za-z]")
_WORD = re.compile(r"[a-z]+")


def tag(text: str | None) -> LangTag | None:
    """ta / tanglish / en for a transcript, or None if it has no letters."""
    if not text or not text.strip():
        return None
    tamil, latin = len(_TAMIL.findall(text)), len(_LATIN.findall(text))
    if tamil + latin == 0:
        return None
    if tamil / (tamil + latin) >= 0.5:
        return "ta"
    if tamil:
        return "tanglish"
    words = set(_WORD.findall(text.casefold()))
    return "tanglish" if words & TANGLISH_WORDS else "en"
