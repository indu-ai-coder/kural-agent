"""Chunking rules (T05): sections for sop/manual/wiki, whole tickets, message groups for chats.

Tokens are approximated as words × 1.3. `chunk_id = {doc_id}#{n:03d}`, numbered from 001.
Headings are recognised in the three styles the corpus uses: `## Heading`, a line that is only
`**bold**`, and a short numbered line such as `1 Safety` or `3. Checks`.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

TOKENS_PER_WORD = 1.3
MAX_TOKENS = 450
OVERLAP_TOKENS = 50
MIN_SECTION_WORDS = 40  # a shorter section is merged into the next one
CHAT_MIN, CHAT_MAX = 5, 10
HEADING_RE = re.compile(
    r"^(?:#{1,6}\s+\S.*"  # markdown heading
    r"|\*\*[^*]{1,80}\*\*:?"  # a bold-only line
    r"|\d{1,2}[.)]?\s+[A-Z][\w ,/&()'-]{0,48})\s*$"  # short numbered heading: "1 Safety"
)
CHAT_LINE_RE = re.compile(r"^\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}\]")


@dataclass(frozen=True)
class Chunk:
    """One retrievable piece of a document."""

    doc_id: str
    n: int
    text: str

    @property
    def chunk_id(self) -> str:
        return f"{self.doc_id}#{self.n:03d}"


def tokens(text: str) -> int:
    """Approximate token count (words × 1.3)."""
    return math.ceil(len(text.split()) * TOKENS_PER_WORD)


def is_heading(line: str) -> bool:
    """True for a heading line in any of the corpus styles."""
    return bool(HEADING_RE.match(line.strip())) and len(line.split()) <= 10


def sections(body: str) -> list[str]:
    """Split a body at headings; each section keeps its heading line."""
    out: list[list[str]] = [[]]
    for line in body.strip().splitlines():
        if is_heading(line) and any(ln.strip() for ln in out[-1]):
            out.append([])
        out[-1].append(line)
    return ["\n".join(s).strip() for s in out if "\n".join(s).strip()]


def merge_small(parts: list[str], min_words: int = MIN_SECTION_WORDS) -> list[str]:
    """Merge a section shorter than `min_words` into the following one (the last into the previous)."""  # noqa: E501
    merged: list[str] = []
    carry = ""
    for part in parts:
        text = f"{carry}\n\n{part}".strip() if carry else part
        if len(text.split()) < min_words:
            carry = text
            continue
        merged.append(text)
        carry = ""
    if carry:
        if merged:
            merged[-1] = f"{merged[-1]}\n\n{carry}"
        else:
            merged.append(carry)
    return merged


def split_long(text: str, max_tokens: int = MAX_TOKENS, overlap: int = OVERLAP_TOKENS) -> list[str]:
    """Split a section over `max_tokens` into word windows with `overlap` tokens shared."""
    if tokens(text) <= max_tokens:
        return [text]
    words = text.split()
    size = int(max_tokens / TOKENS_PER_WORD)
    step = size - int(overlap / TOKENS_PER_WORD)
    pieces = []
    for start in range(0, len(words), step):
        pieces.append(" ".join(words[start : start + size]))
        if start + size >= len(words):
            break
    return pieces


def chunk_sections(doc_id: str, body: str) -> list[Chunk]:
    """sop / manual / wiki: heading sections, small ones merged, long ones split."""
    texts = [piece for part in merge_small(sections(body)) for piece in split_long(part)]
    return [Chunk(doc_id, i, t) for i, t in enumerate(texts, start=1)]


def chat_groups(n_messages: int, low: int = CHAT_MIN, high: int = CHAT_MAX) -> list[int]:
    """Balanced group sizes within [low, high] (a short chat stays one group)."""
    if n_messages <= high:
        return [n_messages]
    groups = math.ceil(n_messages / high)
    base, extra = divmod(n_messages, groups)
    sizes = [base + (1 if i < extra else 0) for i in range(groups)]
    assert all(low <= s <= high for s in sizes), sizes
    return sizes


def chunk_chat(doc_id: str, body: str) -> list[Chunk]:
    """chat: groups of 5–10 messages, never splitting a message (continuation lines stay)."""
    messages: list[str] = []
    for line in body.strip().splitlines():
        if CHAT_LINE_RE.match(line) or not messages:
            messages.append(line)
        elif line.strip():
            messages[-1] += "\n" + line
    chunks, start = [], 0
    for i, size in enumerate(chat_groups(len(messages)), start=1):
        chunks.append(Chunk(doc_id, i, "\n".join(messages[start : start + size])))
        start += size
    return chunks


def chunk_document(doc_id: str, source_type: str, body: str) -> list[Chunk]:
    """Chunks for one document by its source type."""
    if source_type == "ticket":
        return [Chunk(doc_id, 1, body.strip())]
    if source_type == "chat":
        return chunk_chat(doc_id, body)
    return chunk_sections(doc_id, body)
