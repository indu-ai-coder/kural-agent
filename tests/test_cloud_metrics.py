"""scripts/cloud_metrics.py: percentile, turn kinds and the summary (no Firestore)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "cloud_metrics", Path(__file__).resolve().parents[1] / "scripts" / "cloud_metrics.py"
)
cm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cm)


def test_nearest_rank_percentile():
    assert cm.pct([], 50) is None
    assert cm.pct([5.0], 95) == 5.0
    assert cm.pct([1.0, 2.0, 3.0, 4.0], 50) == 2.0
    assert cm.pct(list(map(float, range(1, 21))), 95) == 19.0


def test_turn_kind_splits_plain_tool_and_write_turns():
    assert cm.turn_kind({"tools": []}) == "plain"
    assert cm.turn_kind({"tools": [{"name": "get_service"}]}) == "tools"
    assert cm.turn_kind({"tools": [{"name": "get_service"}, {"name": "confirm_action"}]}) == "write"


def test_report_counts_outcomes_actions_and_readback():
    turns = [
        {
            "tools": [],
            "ttfa_ms": 1500.0,
            "hops": {"relay_first_audio_ms": 900.0},
            "cost_est_usd": 0.01,
        },
        {
            "tools": [{"name": "search_knowledge", "ms": 240.0}],
            "ttfa_ms": 3000.0,
            "cost_est_usd": 0.02,
        },
    ]
    sessions = [
        {"turns": 2, "outcome": "resolved", "readback_checks": 1, "readback_mismatches": 0},
        {"turns": 0, "outcome": None},  # no user turn: not counted
    ]
    actions = [{"action_type": "create_service_request", "status": "committed"}]
    r = cm.report(turns, sessions, actions)
    assert r["turns"] == 2 and r["sessions_with_turns"] == 1
    assert r["ttfa_client"]["plain"]["p50"] == 1500.0 and r["ttfa_client"]["tools"]["n"] == 1
    assert r["tool_ms"]["search_knowledge"]["p50"] == 240.0
    assert r["actions"] == {"create_service_request:committed": 1}
    assert r["readback"] == {"checks": 1, "mismatches": 0}
