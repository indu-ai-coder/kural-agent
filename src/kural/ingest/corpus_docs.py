"""Corpus files: front matter (contracts/data-models.md §5), reviewed-file protection, fact checks.

Fact checks are loose on wording but strict on anchors: every number, ID and threshold in a
`must_contain` fact must appear verbatim (after normalising minus signs, ×, spacing), and a share
of its content words must appear too (lower for Tamil text, where words are translated).
A fact from another document whose anchors *and* words all appear counts as a leak.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

FRONT_MATTER_KEYS = (
    "doc_id",
    "source_type",
    "title",
    "lang",
    "service_tags",
    "cabinet_ids",
    "uri",
    "scenario_ids",
    "reviewed_by",
)
SOURCE_TYPES = {"sop", "manual", "ticket", "chat", "wiki"}
LANGS = {"en", "ta", "mixed"}
SERVICE_TAGS = {"ftth", "wifi", "dth"}
STOPWORDS = set(
    "a an the and or of to in on at for with by from is are be means as if it its no not than "
    "then this that these those into after before same any all one two first there their them "
    "was were has have had what when which who still only more most".split()
)
WORD_SHARE_EN = 0.6
WORD_SHARE_TA = 0.2
MIN_TAMIL_SHARE = 0.3  # of letters in a 'ta' document
COPY_WORDS = 6  # an English run this long from a fact = pasted
ANCHOR_RE = re.compile(
    r"[A-Z][A-Z0-9]*-[A-Z0-9-]*\d[A-Z0-9-]*"  # IDs: CAB-C14, SVC-88107, E-16, SPLITTER-1X8
    r"|-?\d+(?:[.:]\d+)?(?:\s?%)?"  # numbers, times, percentages: -27, 22:40, 40%, 2.4
)


def doc_path(corpus_dir: Path, source_type: str, doc_id: str) -> Path:
    """data/corpus/<source_type>/<doc_id>.md"""
    return corpus_dir / source_type / f"{doc_id}.md"


def render(meta: dict[str, Any], body: str) -> str:
    """Markdown file with YAML front matter in the contract's key order and style."""

    def flow(items: list[str]) -> str:
        return "[" + ", ".join(items) + "]"

    lines = ["---"]
    for key in FRONT_MATTER_KEYS:
        value = meta[key]
        if isinstance(value, list):
            lines.append(f"{key}: {flow(value)}")
        elif key in ("title", "uri", "reviewed_by"):
            lines.append(f"{key}: {json.dumps(value, ensure_ascii=False)}")
        else:
            lines.append(f"{key}: {value}")
    lines.append("---")
    return "\n".join(lines) + "\n" + body.strip() + "\n"


def parse(text: str) -> tuple[dict[str, Any], str]:
    """(front matter, body); ValueError if the front matter is missing."""
    m = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n(.*)\Z", text, re.DOTALL)
    if not m:
        raise ValueError("missing YAML front matter")
    meta = yaml.safe_load(m.group(1)) or {}
    if not isinstance(meta, dict):
        raise ValueError("front matter is not a mapping")
    return meta, m.group(2)


def front_matter_errors(meta: dict[str, Any], expected_id: str | None = None) -> list[str]:
    """Problems with the front matter (empty list = valid)."""
    errors = [f"missing key {k}" for k in FRONT_MATTER_KEYS if k not in meta]
    if errors:
        return errors
    if expected_id and meta["doc_id"] != expected_id:
        errors.append(f"doc_id {meta['doc_id']} != {expected_id}")
    if meta["source_type"] not in SOURCE_TYPES:
        errors.append(f"bad source_type {meta['source_type']}")
    if meta["lang"] not in LANGS:
        errors.append(f"bad lang {meta['lang']}")
    if not set(meta["service_tags"]) <= SERVICE_TAGS or not meta["service_tags"]:
        errors.append(f"bad service_tags {meta['service_tags']}")
    if any(not re.fullmatch(r"CAB-C1[1-6]", c) for c in meta["cabinet_ids"]):
        errors.append(f"bad cabinet_ids {meta['cabinet_ids']}")
    if meta["uri"] != f"kb://{meta['source_type']}/{meta['doc_id']}":
        errors.append(f"bad uri {meta['uri']}")
    if not str(meta["title"]).startswith(meta["doc_id"]):
        errors.append("title must start with the doc_id")
    return errors


def is_reviewed(path: Path) -> bool:
    """True if the file exists and a human has set `reviewed_by` (never overwrite it)."""
    if not path.is_file():
        return False
    try:
        meta, _ = parse(path.read_text(encoding="utf-8"))
    except ValueError:
        return False
    return bool(str(meta.get("reviewed_by") or "").strip())


def normalise(text: str) -> str:
    """Lower-case, unify minus signs/multiplication/hyphens and collapse spaces."""
    text = text.replace("−", "-").replace("–", "-").replace("×", "x")
    text = re.sub(r"(\d)\s*x\s*(\d)", r"\1x\2", text)
    text = re.sub(r"(\d)\s+%", r"\1%", text)
    text = re.sub(r"\s+", " ", text)
    return text.casefold()


def anchors(fact: str) -> list[str]:
    """Numbers, times, percentages and IDs that must appear verbatim."""
    found = []
    for raw in ANCHOR_RE.findall(fact.replace("−", "-")):
        token = normalise(raw.strip()).replace(" %", "%")
        if token and token not in found:
            found.append(token)
    return found


def content_words(fact: str) -> list[str]:
    """Significant English words of a fact (no stopwords, numbers or IDs)."""
    text = normalise(ANCHOR_RE.sub(" ", fact))
    words = re.findall(r"[a-z][a-z/-]{2,}", text)
    return [w for w in dict.fromkeys(words) if w not in STOPWORDS]


def _cabinet_variants(token: str) -> list[str]:
    """CAB-C14, C-14 and C14 all name the same cabinet."""
    m = re.fullmatch(r"(?:cab-)?c-?(1[1-6])", token)
    return [f"cab-c{m.group(1)}", f"c-{m.group(1)}", f"c{m.group(1)}"] if m else [token]


def fact_status(fact: str, text: str, lang: str) -> tuple[bool, list[str]]:
    """(present?, what is missing) for one fact in a document body."""
    body = normalise(text)
    missing = [a for a in anchors(fact) if not any(v in body for v in _cabinet_variants(a))]
    words = content_words(fact)
    share = WORD_SHARE_TA if lang in ("ta", "mixed") else WORD_SHARE_EN
    absent = [w for w in words if w not in body]
    if words and (len(words) - len(absent)) / len(words) < share:
        missing.append(f"words {absent[:6]}")
    return not missing, missing


def tamil_share(text: str) -> float:
    """Share of letters in Tamil script (U+0B80–U+0BFF)."""
    tamil = len(re.findall(r"[\u0B80-\u0BFF]", text))
    latin = len(re.findall(r"[A-Za-z]", text))
    return tamil / (tamil + latin) if tamil + latin else 0.0


def pasted_english(fact: str, text: str) -> bool:
    """True if a run of COPY_WORDS consecutive words of the fact appears verbatim."""
    words = re.findall(r"\S+", normalise(fact))
    body = normalise(text)
    return any(
        " ".join(words[i : i + COPY_WORDS]) in body for i in range(len(words) - COPY_WORDS + 1)
    )


def is_leak(fact: str, text: str) -> bool:
    """A fact owned by another document appears here (≥ 2 anchors and ≥ 80% of its words)."""
    found = anchors(fact)
    if len(found) < 2:
        return False
    body = normalise(text)
    if not all(any(v in body for v in _cabinet_variants(a)) for a in found):
        return False
    words = content_words(fact)
    return not words or sum(w in body for w in words) / len(words) >= 0.8
