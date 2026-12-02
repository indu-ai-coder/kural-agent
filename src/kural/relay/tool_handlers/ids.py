"""Normalise IDs the model passes from speech ("88107", "S V C 88107", "C-14").

Engineers read IDs digit by digit, so the model's arguments vary. Backends get canonical IDs.
"""

from __future__ import annotations

import re

SERVICE_DIGITS = 5
_CABINET = re.compile(r"(?:CAB)?\W*C\W*(1[1-6])\b", re.IGNORECASE)


def service_id(raw: str | None) -> str | None:
    """'88107', 'svc 88107', 'S V C-8 8 1 0 7' → 'SVC-88107'; anything else unchanged."""
    if not raw or not raw.strip():
        return None
    digits = re.sub(r"\D", "", raw)
    if len(digits) == SERVICE_DIGITS:
        return f"SVC-{digits}"
    return raw.strip().upper()


def cabinet_id(raw: str | None) -> str | None:
    """'C-14', 'c14', 'CAB C14', 'cab-c14' → 'CAB-C14'; anything else unchanged."""
    if not raw or not raw.strip():
        return None
    m = _CABINET.fullmatch(raw.strip()) or _CABINET.search(raw)
    return f"CAB-C{m.group(1)}" if m else raw.strip().upper()
