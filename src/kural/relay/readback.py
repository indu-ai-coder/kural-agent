"""Did Kural say the guard's read-back? A deterministic check of the critical values (decision 48).

The guard builds `readback_text` in code from the pending action. Kural must speak that text,
not a paraphrase: a live run proposed "2.4 GHz channel 1" while Kural said "move to 5 GHz",
and another asked "update SR-20004?" while a new SR was pending. This check extracts the
values that decide what gets written (target IDs, priority, team, band, channel) from the
read-back, requires each in the spoken transcript, and flags values that contradict them.
It measures; it does not block (the guard's rules and the on-screen card do that).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# Team names as Kural may say them (English or Tamil script). A match needs the word "team"
# (English, or the Tamil stem டீம, which also covers டீமிற்கு / டீமுக்கு / டீம்-க்கு) right after
# it, so "NOC chat" or "பைபர் கேபிள்" (fibre cable) never count as a team (decision 54).
TEAM_WORDS: dict[str, tuple[str, ...]] = {
    "fibre": ("fibre", "fiber", "பைபர்", "ஃபைபர்", "பைபர", "ஃபைபர"),
    "noc": ("noc", "என்ஓசி", "என் ஓ சி", "என்.ஓ.சி.", "என்.ஓ.சி"),
    "dth": ("dth", "டிடிஎச்", "டி டி எச்", "டி.டி.எச்.", "டி.டி.எச்"),
    "cpe": ("cpe", "சிபிஇ", "சி பி இ", "சி.பி.இ.", "சி.பி.இ"),
}
_EDGE = r"(?<![\w஀-௿])"  # not inside a word (works for Tamil, unlike \b)
_TEAMS = {
    team: re.compile(
        _EDGE + "(?:" + "|".join(re.escape(w) for w in words) + r")\s*-?\s*(?:team|டீம)"
    )
    for team, words in TEAM_WORDS.items()
}
_ID = re.compile(r"\b(svc|cab|sr|ra)[\s\-]*([a-z]?\d+)\b")
_PRIORITY = re.compile(r"\bp\s*([1-4])\b")
_BAND = re.compile(r"\b(2\.4|5)\s*ghz\b")
_CHANNEL = re.compile(r"\bchannel\s*(\d{1,3})\b")

# Kinds where any other heard value contradicts the proposal. Band/channel count only when the
# proposed value was not said (Kural may describe the current state: "channel 6 congested");
# extra service/cabinet IDs are context; any SR/RA ID points at an existing record.
_STRICT = ("record", "priority", "team")


@dataclass(frozen=True)
class ReadbackCheck:
    matched: bool
    missing: list[str] = field(default_factory=list)  # read-back values not heard
    conflicts: list[str] = field(default_factory=list)  # heard values contradicting it


def _norm(text: str) -> str:
    return " ".join((text or "").casefold().replace("‑", "-").split())


def _values(text: str) -> dict[str, set[str]]:
    t = _norm(text)
    ids = {f"{a}-{b}" for a, b in _ID.findall(t)}
    return {
        "target": {i for i in ids if i.startswith(("svc-", "cab-"))},
        "record": {i for i in ids if i.startswith(("sr-", "ra-"))},
        "priority": {f"p{p}" for p in _PRIORITY.findall(t)},
        "team": {team for team, pattern in _TEAMS.items() if pattern.search(t)},
        "band": {f"{b} ghz" for b in _BAND.findall(t)},
        "channel": {f"channel {c}" for c in _CHANNEL.findall(t)},
    }


def check_readback(spoken: str, readback_text: str) -> ReadbackCheck:
    """All critical read-back values heard, and none of them contradicted."""
    want, heard = _values(readback_text), _values(spoken)
    missing = sorted(v for kind in want for v in want[kind] - heard[kind])
    conflicts = sorted(
        v
        for kind in want
        if kind in _STRICT or (kind in ("band", "channel") and want[kind] - heard[kind])
        for v in heard[kind] - want[kind]
    )
    return ReadbackCheck(not missing and not conflicts, missing, conflicts)
