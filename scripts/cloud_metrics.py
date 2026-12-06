"""Summarise the per-turn and per-session metrics the relay wrote to Firestore (read-only).

Every user turn on the deployed relay writes one `turns` doc (TTFA, hop times, tools, cost) and
every session one `sessions` doc (outcome, writes, read-back checks); see docs/api.md §1. This
script turns them into the numbers in docs/eval-report.md ("Cloud Run sessions").

    uv run python scripts/cloud_metrics.py --since 2026-12-04T16:00:00Z
    uv run python scripts/cloud_metrics.py --since 2026-12-04T16:00:00Z --markdown

Reads GOOGLE_CLOUD_PROJECT / FIRESTORE_DATABASE from Settings. It never writes.
"""

from __future__ import annotations

import argparse
import asyncio
import math
import statistics
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from kural.shared.config import get_settings
from kural.shared.firestore import get_db

WRITE_TOOLS = {"confirm_action"}


def pct(values: list[float], p: float) -> float | None:
    """Nearest-rank percentile (p in 0..100); None for an empty list."""
    if not values:
        return None
    ordered = sorted(values)
    k = max(0, min(len(ordered) - 1, math.ceil(p / 100 * len(ordered)) - 1))
    return ordered[k]


def summarise(values: list[float]) -> dict[str, Any]:
    """n, p50, p95 and mean of a list of milliseconds."""
    return {
        "n": len(values),
        "p50": pct(values, 50),
        "p95": pct(values, 95),
        "mean": statistics.fmean(values) if values else None,
    }


def turn_kind(doc: dict[str, Any]) -> str:
    """plain (no tools) | tools (reads/proposals) | write (confirm_action in the turn)."""
    names = {t.get("name") for t in doc.get("tools") or []}
    if names & WRITE_TOOLS:
        return "write"
    return "tools" if names else "plain"


async def load(since: datetime) -> tuple[list[dict], list[dict], list[dict]]:
    """Turns, sessions and pending actions at or after `since`."""
    db = get_db()
    turns = [d.to_dict() async for d in db.collection("turns").stream()]
    sessions = [d.to_dict() async for d in db.collection("sessions").stream()]
    actions = [d.to_dict() async for d in db.collection("pending_actions").stream()]
    floor = datetime.min.replace(tzinfo=UTC)

    def keep(d: dict) -> bool:
        return (d.get("ended_at") or d.get("started_at") or d.get("created_at") or floor) >= since

    return (
        [t for t in turns if keep(t)],
        [s for s in sessions if keep(s)],
        [a for a in actions if keep(a)],
    )


def report(turns: list[dict], sessions: list[dict], actions: list[dict]) -> dict[str, Any]:
    """The summary figures."""
    by_kind: dict[str, list[float]] = {"plain": [], "tools": [], "write": []}
    relay: dict[str, list[float]] = {"plain": [], "tools": [], "write": []}
    for t in turns:
        kind = turn_kind(t)
        if t.get("ttfa_ms") is not None:
            by_kind[kind].append(float(t["ttfa_ms"]))
        first = (t.get("hops") or {}).get("relay_first_audio_ms")
        if first is not None:
            relay[kind].append(float(first))
    tool_ms: dict[str, list[float]] = {}
    for t in turns:
        for call in t.get("tools") or []:
            if call.get("ms") is not None:
                tool_ms.setdefault(call["name"], []).append(float(call["ms"]))
    costs = [float(t["cost_est_usd"]) for t in turns if t.get("cost_est_usd") is not None]
    outcomes = Counter((s.get("outcome") or "open") for s in sessions if (s.get("turns") or 0) > 0)
    checks = sum(s.get("readback_checks") or 0 for s in sessions)
    mismatches = sum(s.get("readback_mismatches") or 0 for s in sessions)
    return {
        "turns": len(turns),
        "sessions_with_turns": sum(outcomes.values()),
        "ttfa_client": {k: summarise(v) for k, v in by_kind.items()},
        "relay_first_audio": {k: summarise(v) for k, v in relay.items()},
        "tool_ms": {k: summarise(v) for k, v in sorted(tool_ms.items())},
        "cost_per_turn_usd": summarise(costs),
        "session_outcomes": dict(outcomes),
        # pending_actions keeps each action's final status (expired ones are removed by TTL)
        "actions": dict(Counter(f"{a.get('action_type')}:{a.get('status')}" for a in actions)),
        "readback": {"checks": checks, "mismatches": mismatches},
    }


def fmt(v: float | None, scale: float = 1.0, digits: int = 0) -> str:
    return "–" if v is None else f"{v * scale:.{digits}f}"


def markdown(r: dict[str, Any], since: datetime) -> str:
    """The eval-report block."""
    lines = [
        f"_From `scripts/cloud_metrics.py --since {since:%Y-%m-%dT%H:%MZ}`: {r['turns']} user "
        f"turns in {r['sessions_with_turns']} sessions on the deployed relay "
        "(Cloud Run, us-central1)._",
        "",
        "| Turn type | n (client TTFA) | TTFA p50 / p95 (s) | relay first audio p50 (s) |",
        "|---|---|---|---|",
    ]
    names = {
        "plain": "No tools",
        "tools": "Tools (reads / proposals)",
        "write": "Confirmation (write)",
    }
    for kind, label in names.items():
        c, rl = r["ttfa_client"][kind], r["relay_first_audio"][kind]
        lines.append(
            f"| {label} | {c['n']} | {fmt(c['p50'], 1e-3, 2)} / {fmt(c['p95'], 1e-3, 2)} "
            f"| {fmt(rl['p50'], 1e-3, 2)} |"
        )
    lines += ["", "| Tool | n | p50 / p95 (ms) |", "|---|---|---|"]
    for name, s in r["tool_ms"].items():
        lines.append(f"| {name} | {s['n']} | {fmt(s['p50'])} / {fmt(s['p95'])} |")
    cost = r["cost_per_turn_usd"]
    rb = r["readback"]
    lines += [
        "",
        f"- Model cost per turn: p50 {fmt(cost['p50'], 100, 2)} US cents, mean "
        f"{fmt(cost['mean'], 100, 2)} (n = {cost['n']}).",
        f"- Session outcomes: {r['session_outcomes']}.",
        f"- Actions still in Firestore by type and final status: {r['actions']}.",
        f"- Read-back checks: {rb['checks']}, mismatches: {rb['mismatches']}.",
    ]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--since", required=True, help="ISO time, e.g. 2026-12-04T16:00:00Z")
    p.add_argument("--markdown", action="store_true", help="print the eval-report block")
    args = p.parse_args()
    since = datetime.fromisoformat(args.since.replace("Z", "+00:00"))
    settings = get_settings()
    if settings.firestore_emulator_host:
        raise SystemExit("FIRESTORE_EMULATOR_HOST is set: this reads the real database only")
    turns, sessions, actions = asyncio.run(load(since))
    r = report(turns, sessions, actions)
    print(markdown(r, since) if args.markdown else r)


if __name__ == "__main__":
    main()
