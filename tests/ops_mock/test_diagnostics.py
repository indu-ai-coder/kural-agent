"""ops-mock pure logic: flags for every scenario, deterministic fix effects, domain checks."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from kural.ingest.seed_data import load_scenarios
from kural.ops_mock.diagnostics import DiagRules, apply_action, diagnose, load_rules
from kural.ops_mock.store import idempotency_doc_id, match_stock
from kural.shared.domain import ACTION_SCOPE, ACTION_SERVICE_TYPE, remote_action_error
from kural.shared.models import RemoteParams

ROOT = Path(__file__).resolve().parents[2]
NOW = datetime(2026, 12, 1, tzinfo=UTC)


def _load(name: str) -> list[dict]:
    return json.loads((ROOT / "data/seed" / f"{name}.json").read_text(encoding="utf-8"))


SERVICES = {s["service_id"]: s for s in _load("services")}
STATES = {s["service_id"]: s for s in _load("line_state")}
STOCK = _load("van_stock")
SCENARIOS = load_scenarios(ROOT / "data/spec/scenarios.yaml")


@pytest.fixture(scope="module")
def rules() -> DiagRules:
    return load_rules()


def run(sid: str, scope: str, rules: DiagRules, state: dict | None = None):
    svc = SERVICES[sid]
    return diagnose(sid, svc["service_type"], state or STATES[sid], scope, rules, NOW)


def section(diag, scope: str):
    return {"line": diag.line, "wifi": diag.wifi, "dth": diag.dth}[scope]


def test_rules_come_from_the_seed_file(rules):
    assert rules.model_dump() == json.loads((ROOT / "data/seed/diag_rules.json").read_text())


@pytest.mark.parametrize(
    "scen", [s for s in SCENARIOS if s.get("diagnostics")], ids=lambda s: s["id"]
)
def test_every_scenario_gets_its_expected_diagnostics(scen, rules):
    scope = scen["diagnostics"]["scope"]
    diag = run(scen["service_id"], scope, rules)
    got = section(diag, scope)
    assert got is not None, scen["id"]
    for key, value in scen["diagnostics"]["expect"].items():
        assert getattr(got, key) == value, (scen["id"], key)
    assert diag.summary_en


def _fix(sid: str, action: str, params: dict, rules: DiagRules):
    svc = SERVICES[sid]
    p = RemoteParams(**params)
    assert remote_action_error(svc["service_type"], action, p) is None
    new, detail = apply_action(STATES[sid], action, p, rules)
    return run(sid, ACTION_SCOPE[action], rules, new), detail


@pytest.mark.parametrize(
    "scen",
    [
        s
        for s in SCENARIOS
        if isinstance(s.get("action"), dict) and s["action"]["type"] == "remote_fix"
    ],
    ids=lambda s: s["id"],
)
def test_every_fix_scenario_gets_its_post_check(scen, rules):
    action = scen["action"]
    diag, _ = _fix(scen["service_id"], action["action"], action.get("params") or {}, rules)
    got = section(diag, ACTION_SCOPE[action["action"]])
    expected = action["post_check"]
    if expected["flag"] == "failed":
        assert got.flag != "ok", scen["id"]
    else:
        assert got.flag == expected["flag"], scen["id"]
    for key, value in expected.items():
        if key != "flag":
            assert getattr(got, key) == value, (scen["id"], key)


def test_s02_congested_then_fixed_on_5ghz_36(rules):
    before = run("SVC-88112", "wifi", rules)
    assert before.wifi.flag == "congested"
    assert "congested (14 neighbours)" in before.summary_en
    after, detail = _fix("SVC-88112", "change_wifi_channel", {"band": "5", "channel": 36}, rules)
    assert (after.wifi.band, after.wifi.channel, after.wifi.flag) == ("5", 36, "ok")
    assert after.summary_en == "Wi-Fi on 5 GHz channel 36, 2 neighbours"
    assert detail == "Wi-Fi moved to 5 GHz channel 36"


def test_reboot_does_not_clear_los(rules):
    diag, detail = _fix("SVC-88107", "reboot_ont", {}, rules)
    assert diag.line.flag == "los"
    assert "LOS remains" in detail


def test_reprovision_only_brings_up_a_line_with_light(rules):
    los, _ = _fix("SVC-88107", "reprovision_ont", {}, rules)
    assert los.line.flag == "los"
    state = copy.deepcopy(STATES["SVC-88115"]) | {"ont_status": "offline"}
    new, _ = apply_action(state, "reprovision_ont", RemoteParams(), rules)
    assert new["ont_status"] == "online"


def test_s05_resync_fixes_entitlement_but_e16_remains(rules):
    before = run("SVC-88126", "dth", rules)
    assert before.dth.flag == "entitlement"
    after, _ = _fix("SVC-88126", "resync_dth_entitlement", {}, rules)
    assert after.dth.entitlement_ok is True
    assert after.dth.flag == "stb_fault"
    assert "E-16 remains" in after.summary_en


def test_resync_without_hint_clears_e16(rules):
    state = {"dth": {"signal_quality_pct": 70, "entitlement_ok": False, "stb_error": "E-16"}}
    new, _ = apply_action(state, "resync_dth_entitlement", RemoteParams(), rules)
    assert new["dth"] == {"signal_quality_pct": 70, "entitlement_ok": True, "stb_error": None}


def test_set_wifi_band_picks_a_default_channel(rules):
    new, _ = apply_action(STATES["SVC-88112"], "set_wifi_band", RemoteParams(band="5"), rules)
    assert (new["wifi"]["band"], new["wifi"]["channel"], new["wifi"]["neighbours_on_channel"]) == (
        "5",
        36,
        2,
    )


def test_apply_action_does_not_mutate_input(rules):
    original = copy.deepcopy(STATES["SVC-88112"])
    apply_action(
        STATES["SVC-88112"], "change_wifi_channel", RemoteParams(band="5", channel=40), rules
    )
    assert STATES["SVC-88112"] == original


def test_flag_thresholds_and_precedence(rules):
    def line(status, rx):
        return run(
            "SVC-88115", "line", rules, {"ont_status": status, "optical_rx_dbm": rx}
        ).line.flag

    assert line("online", -27.0) == "ok"  # boundary: low only below -27
    assert line("online", -27.1) == "low_power"
    assert line("online", -30.0) == "los"  # at or below -30 counts as LOS
    assert line("offline", -20.0) == "offline"
    wifi = {
        "band": "5",
        "channel": 36,
        "neighbours_on_channel": 11,
        "clients": 2,
        "mesh_backhaul": "weak",
    }  # noqa: E501
    assert run("SVC-88115", "wifi", rules, {"wifi": wifi}).wifi.flag == "congested"
    wifi["neighbours_on_channel"] = 10
    assert run("SVC-88115", "wifi", rules, {"wifi": wifi}).wifi.flag == "weak_backhaul"


def test_scope_selects_sections(rules):
    ftth = run("SVC-88112", "all", rules)
    assert ftth.line and ftth.wifi and ftth.dth is None
    assert run("SVC-88112", "dth", rules).summary_en.startswith("No dth diagnostics")
    dth = run("SVC-88124", "all", rules)
    assert dth.dth and dth.line is None and dth.wifi is None


@pytest.mark.parametrize(
    ("stype", "action", "params", "error"),
    [
        ("dth", "reboot_ont", {}, "needs a ftth service"),
        ("ftth", "resync_dth_entitlement", {}, "needs a dth service"),
        ("ftth", "change_wifi_channel", {"band": "5"}, "needs band and channel"),
        ("ftth", "change_wifi_channel", {"band": "2.4", "channel": 36}, "not allowed on 2.4 GHz"),
        ("ftth", "change_wifi_channel", {"band": "5", "channel": 52}, "not allowed on 5 GHz"),
        ("ftth", "set_wifi_band", {}, "needs band"),
        ("ftth", "change_wifi_channel", {"band": "2.4", "channel": 11}, None),
    ],
)
def test_remote_action_rules(stype, action, params, error):
    result = remote_action_error(stype, action, RemoteParams(**params))
    assert (result is None) if error is None else (error in result)


def test_every_action_has_a_scope():
    assert set(ACTION_SCOPE) == set(ACTION_SERVICE_TYPE)


def test_match_stock_search_rules():
    hits = match_stock(STOCK, "patch cord", None)
    assert hits and all("patch cord" in h["name"].lower() for h in hits)
    assert len(match_stock(STOCK, "a", None)) <= 5
    tamil = match_stock(STOCK, "பேட்ச் கார்டு", None)
    assert {h["part_no"] for h in tamil} <= {"PATCH-SCAPC-3M", "PATCH-SCAPC-10M"} and tamil
    assert match_stock(STOCK, "patch-scapc-3m", None)[0]["part_no"] == "PATCH-SCAPC-3M"
    assert match_stock(STOCK, "patch cord", "dth") == []
    stb = match_stock(STOCK, "HD set-top", "dth")
    assert stb[-1]["qty"] == 0 and stb[-1]["lead_time_days"] == 1  # empty van row kept, last
    assert match_stock(STOCK, "   ", None) == []


def test_idempotency_doc_id_is_scoped_and_safe():
    a = idempotency_doc_id("service-requests", "ca_x/y")
    assert "/" not in a and len(a) == 64
    assert a != idempotency_doc_id("actions:SVC-88112", "ca_x/y")
