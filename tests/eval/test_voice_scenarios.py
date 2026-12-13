"""data/eval/voice_scenarios.yaml stays well-formed for the T22 harness."""

from __future__ import annotations

import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
_DECLS = json.loads((ROOT / "contracts/tools.json").read_text("utf-8"))["function_declarations"]
TOOLS = {t["name"] for t in _DECLS}
ACTIONS = {"none", "propose", "confirm", "cancel", "any"}  # any: either is fine in that turn


def load() -> list[dict]:
    return yaml.safe_load((ROOT / "data/eval/voice_scenarios.yaml").read_text("utf-8"))["scenarios"]


def test_every_turn_is_spoken_or_typed_with_known_tools() -> None:
    scenarios = load()
    assert len({s["id"] for s in scenarios}) == len(scenarios)
    for s in scenarios:
        assert s["audio"].startswith("data/eval/audio/") and s["turns"]
        assert "say" in s["turns"][0], f"{s['id']}: the first turn must be spoken"
        for turn in s["turns"]:
            assert ("say" in turn) != ("text" in turn), s["id"]
            exp = turn["expect"]
            assert set(exp["tools"]) <= TOOLS and set(exp.get("tool_args", {})) <= set(exp["tools"])
            assert exp["action"] in ACTIONS and exp["facts"]


def test_v01_late_service_id_must_surface_the_cabinet_incident() -> None:
    v01 = next(s for s in load() if s["id"] == "V01")
    first, second = v01["turns"]
    assert "SVC-" not in first["say"] and second["text"] == "SVC-88107"
    assert second["expect"]["tool_args"]["get_service"]["service_id"] == "SVC-88107"
    assert "CHAT-20261118-NOC" in second["expect"]["citations"]
