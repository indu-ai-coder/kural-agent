"""Compare replay CSVs: TTFA, acknowledgement ("filler") use and reply script per run.

    uv run python spike/compare.py spike/out/<before>.csv spike/out/<after>.csv ...

Acknowledgements are counted per *sentence*: "Oru nimisham, check panren." is one, not two.
A turn "repeats" when it has two or more. Script match per clip language (from the file name):
ta → mostly Tamil script; en → no Tamil script; tanglish → mostly English letters (v3 rule).
"""

from __future__ import annotations

import argparse
import csv
import re
import statistics
from dataclasses import dataclass
from pathlib import Path

ACK_PHRASES = (
    # romanised / English
    "oru nimisham", "one moment", "one minute", "one sec", "just a moment", "let me check",
    "checking", "check panren", "check pannuren", "check panran", "check pandren",
    "paakuren", "paakren", "paarkiren", "paakkaren",
    # Tamil script
    "ஒரு நிமிஷம்", "செக் பண்றேன்", "செக் பண்ணுறேன்", "செக் பண்ணுகிறேன்",
    "பார்க்கிறேன்", "பார்க்குறேன்", "பாக்குறேன்",
)  # fmt: skip
_SENTENCE_END = re.compile(r"(?<=[.?!।])\s*")
_TAMIL = re.compile(r"[஀-௿]")
_LATIN = re.compile(r"[A-Za-z]")


def sentences(text: str) -> list[str]:
    """Split a transcript into sentences (handles 'panren.Oru' with no space)."""
    return [s.strip() for s in _SENTENCE_END.split(text or "") if s.strip()]


def is_ack(sentence: str) -> bool:
    """True if the sentence contains an acknowledgement phrase."""
    low = sentence.lower()
    return any(phrase in low for phrase in ACK_PHRASES)


def ack_count(text: str) -> int:
    """Number of acknowledgement sentences in a transcript."""
    return sum(1 for s in sentences(text) if is_ack(s))


def opens_with_ack(text: str) -> bool:
    """True if the first sentence is an acknowledgement."""
    first = sentences(text)[:1]
    return bool(first) and is_ack(first[0])


def tamil_share(text: str) -> float | None:
    """Share of letters in Tamil script (vs Latin); None if there are no letters."""
    tamil, latin = len(_TAMIL.findall(text or "")), len(_LATIN.findall(text or ""))
    return None if tamil + latin == 0 else tamil / (tamil + latin)


def script_ok(lang: str, text: str) -> bool | None:
    """Does the reply's script match the clip language? None if it can't be judged."""
    share = tamil_share(text)
    if share is None:
        return None
    if lang == "ta":
        return share >= 0.5
    if lang == "en":
        return share < 0.1
    if lang == "tanglish":
        return share < 0.5
    return None


@dataclass
class Summary:
    """Aggregates for one CSV and noise condition (successful turns only)."""

    label: str
    turns: int
    errors: int
    ttfa_p50: float | None
    turn_p50: float | None
    acks: int
    ack_turns: int
    repeat_turns: int
    open_ack_turns: int
    ack_no_tool_turns: int
    script_ok: int
    script_judged: int


def summarise(label: str, rows: list[dict]) -> Summary:
    """Summary of replay rows (one noise condition of one CSV)."""
    ok = [r for r in rows if not r.get("error")]
    texts = [r.get("agent_transcript", "") for r in ok]
    acks = [ack_count(t) for t in texts]
    judged = [script_ok(r.get("lang", ""), r.get("agent_transcript", "")) for r in ok]

    def p50(key: str) -> float | None:
        values = [float(r[key]) for r in ok if r.get(key) not in (None, "")]
        return statistics.median(values) if values else None

    return Summary(
        label=label,
        turns=len(ok),
        errors=len(rows) - len(ok),
        ttfa_p50=p50("ttfa_ms"),
        turn_p50=p50("turn_ms"),
        acks=sum(acks),
        ack_turns=sum(1 for a in acks if a),
        repeat_turns=sum(1 for a in acks if a >= 2),
        open_ack_turns=sum(1 for t in texts if opens_with_ack(t)),
        ack_no_tool_turns=sum(
            1 for a, r in zip(acks, ok, strict=True) if a and not r.get("tool_calls")
        ),
        script_ok=sum(1 for j in judged if j),
        script_judged=sum(1 for j in judged if j is not None),
    )


def load(path: Path) -> list[dict]:
    """Rows of a replay CSV."""
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> None:
    p = argparse.ArgumentParser(description="Compare spike replay CSVs")
    p.add_argument("csvs", nargs="+", type=Path)
    args = p.parse_args()
    head = (
        "| Run | Noise | Turns (err) | TTFA p50 | turn p50 | Ack sentences | Turns with ack "
        "| Repeated in turn | Opens with ack | Ack, no tool call | Script match |"
    )
    print(head)
    print("|" + "---|" * 11)
    for path in args.csvs:
        rows = load(path)
        for noise in sorted({r["noise"] for r in rows}):
            s = summarise(path.stem, [r for r in rows if r["noise"] == noise])
            print(
                f"| {s.label} | {noise} | {s.turns} ({s.errors}) | {s.ttfa_p50} | {s.turn_p50} "
                f"| {s.acks} | {s.ack_turns}/{s.turns} | {s.repeat_turns} | {s.open_ack_turns} "
                f"| {s.ack_no_tool_turns} | {s.script_ok}/{s.script_judged} |"
            )


if __name__ == "__main__":
    main()
