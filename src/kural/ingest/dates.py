"""Document date for chats and tickets, without an LLM (decision 42).

Chats carry it in the ID (`CHAT-20261118-NOC`); tickets in a `Date:` line, written as
`2026-10-27`, `12 August 2026` or `14 Oct 2026`. Other source types have no event date.
"""

from __future__ import annotations

import re
from datetime import date, datetime

_CHAT_ID = re.compile(r"^CHAT-(\d{8})-")
_DATE_LINE = re.compile(r"^\W*Date:\W*\s*(.+?)\s*$", re.MULTILINE | re.IGNORECASE)
_FORMATS = ("%Y-%m-%d", "%d %B %Y", "%d %b %Y")


def parse_date(text: str) -> date | None:
    """`2026-10-27`, `12 August 2026` or `14 Oct 2026` → date; anything else → None."""
    cleaned = text.strip().strip("*").strip()
    for fmt in _FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date()
        except ValueError:
            continue
    return None


def doc_date(doc_id: str, source_type: str, body: str) -> str | None:
    """ISO date of the event a chat or ticket records, or None."""
    if source_type == "chat":
        m = _CHAT_ID.match(doc_id)
        return datetime.strptime(m.group(1), "%Y%m%d").date().isoformat() if m else None
    if source_type == "ticket":
        m = _DATE_LINE.search(body)
        found = parse_date(m.group(1)) if m else None
        return found.isoformat() if found else None
    return None
