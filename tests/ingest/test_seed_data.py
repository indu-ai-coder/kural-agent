"""T04a: deterministic seed matches mock-data-spec, decision 25 and every scenario."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kural.ingest.generate import main, write_seed
from kural.ingest.seed_data import (
    AREA_CABINETS,
    PARTS,
    assign_cabinets,
    build_all,
    load_scenarios,
)
from kural.shared.models import Service, StockItem

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "data/spec/scenarios.yaml"
SEED_DIR = ROOT / "data/seed"


@pytest.fixture(scope="module")
def seed() -> dict:
    return build_all(SPEC)


@pytest.fixture(scope="module")
def scenarios() -> list[dict]:
    return load_scenarios(SPEC)


def test_build_is_deterministic(seed):
    assert build_all(SPEC) == seed


def test_committed_seed_files_are_up_to_date(seed):
    """data/seed/*.json must be regenerated whenever the spec or generator changes."""
    for name, data in seed.items():
        on_disk = json.loads((SEED_DIR / f"{name}.json").read_text(encoding="utf-8"))
        assert on_disk == data, f"{name}.json is stale: run kural.ingest.generate --seed"


def test_services_shape_and_counts(seed):
    services = seed["services"]
    assert len(services) == 30
    ids = [s["service_id"] for s in services]
    assert ids == [f"SVC-{n}" for n in range(88101, 88131)]
    for svc in services:
        Service.model_validate(svc | {"open_requests": 0})  # contract shape
        if svc["service_type"] == "ftth":
            assert svc["cabinet_id"] in AREA_CABINETS[svc["area"]]
            assert any(d["kind"] == "ont" for d in svc["devices"])
        else:
            assert int(svc["service_id"][4:]) >= 88123
            assert svc["cabinet_id"] is None
            assert {d["kind"] for d in svc["devices"]} == {"stb", "lnb", "dish"}
    assert sum(s["service_type"] == "dth" for s in services) == 8


def test_no_customer_personal_data(seed):
    text = json.dumps(seed["services"]) + json.dumps(seed["line_state"])
    for forbidden in ('name"', "phone", "address", "email"):
        assert forbidden not in text.lower()


def test_scenario_services_are_where_the_scenarios_say(seed, scenarios):
    services = {s["service_id"]: s for s in seed["services"]}
    for scen in scenarios:
        svc = services[scen["service_id"]]
        assert svc["area"] == scen["area"], scen["id"]
        assert svc["cabinet_id"] == scen.get("cabinet_id"), scen["id"]


def test_scenario_line_state_matches_expect(seed, scenarios):
    states = {s["service_id"]: s for s in seed["line_state"]}
    for scen in scenarios:
        expect = (scen.get("diagnostics") or {}).get("expect") or {}
        state = states[scen["service_id"]]
        for key, value in expect.items():
            if key == "flag":
                continue  # flags are derived by ops-mock (tested in tests/ops_mock)
            found = state.get(key, (state["wifi"] or {}).get(key, (state["dth"] or {}).get(key)))
            assert found == value, (scen["id"], key)


def test_cabinet_outages_cover_the_whole_cabinet(seed):
    services = {s["service_id"]: s for s in seed["services"]}
    for cabinet, count in (("CAB-C14", 9), ("CAB-C16", 6)):  # S01 splitter, S06 feeder cut
        on_cab = [
            s for s in seed["line_state"] if services[s["service_id"]]["cabinet_id"] == cabinet
        ]
        assert len(on_cab) == count
        assert all(s["ont_status"] == "los" for s in on_cab)
    healthy = [
        s for s in seed["line_state"] if services[s["service_id"]]["cabinet_id"] == "CAB-C11"
    ]
    assert all(s["ont_status"] == "online" for s in healthy)


def test_after_hints_come_from_post_checks(seed):
    states = {s["service_id"]: s for s in seed["line_state"]}
    assert states["SVC-88126"]["after"] == {
        "resync_dth_entitlement": {"dth": {"stb_error": "E-16", "entitlement_ok": True}}
    }
    assert states["SVC-88121"]["after"] == {"reboot_ont": {"ont_status": "online"}}
    assert "after" not in states["SVC-88112"]  # S02 has no overrides


def test_mesh_scenario_has_a_mesh_node(seed):
    s07 = next(s for s in seed["services"] if s["service_id"] == "SVC-88118")
    assert any(d["kind"] == "mesh" for d in s07["devices"])


def test_van_stock(seed, scenarios):
    rows = seed["van_stock"]
    assert 38 <= len(rows) <= 42
    assert sum(r["qty"] == 0 for r in rows) == 4
    assert {r["location"] for r in rows} == {"VAN-07", "VAN-11", "VAN-15", "STORE-CHS"}
    assert {r["part_no"] for r in rows if r["location"] == "STORE-CHS"} == set(PARTS)
    for row in rows:
        StockItem.model_validate(row)
        if row["qty"] == 0:
            assert row["lead_time_days"] > 0
    index = {(r["location"], r["part_no"]): r for r in rows}
    for scen in scenarios:
        check = scen.get("stock_check")
        if check:
            assert index[(check["location"], check["part_no"])]["qty"] == check["expected_qty"]
    # every part a scenario SR needs exists in the catalogue
    for scen in scenarios:
        action = scen.get("action")
        if not isinstance(action, dict):  # "none"
            continue
        for step in (action, action.get("follow_up")):
            if not step:
                continue
            for part in step.get("parts") or []:
                assert part["part_no"] in PARTS, scen["id"]


def test_diag_rules_match_the_spec(seed):
    assert seed["diag_rules"] == {
        "optical_low_dbm": -27,
        "optical_los_dbm": -30,
        "wifi_congested_neighbours": 10,
        "dth_weak_signal_pct": 40,
    }


def test_assign_cabinets_rejects_overfull_cabinet():
    scenarios = [
        {"id": "X", "service_id": "SVC-88115", "cabinet_id": "CAB-C15"},
        {"id": "Y", "service_id": "SVC-88116", "cabinet_id": "CAB-C15"},
    ]
    with pytest.raises(ValueError, match="CAB-C15"):
        assign_cabinets(scenarios)


def test_wrong_area_in_scenario_fails(tmp_path):
    bad = load_scenarios(SPEC)
    bad[0]["area"] = "Adyar"  # S01's cabinet CAB-C14 is in Velachery
    spec = tmp_path / "s.yaml"
    import yaml

    spec.write_text(yaml.safe_dump(bad, allow_unicode=True), encoding="utf-8")
    with pytest.raises(ValueError, match="area"):
        build_all(spec)


def test_write_seed_and_cli(tmp_path, capsys):
    written = write_seed(SPEC, tmp_path)
    assert sorted(written) == ["diag_rules", "line_state", "services", "van_stock"]
    main(["--spec", str(SPEC), "--seed", "--seed-out", str(tmp_path)])
    assert "services=30" in capsys.readouterr().out
    # without --seed the CLI generates the corpus; a dry run calls no model and exits 0
    with pytest.raises(SystemExit) as done:
        main(["--spec", str(SPEC), "--only", "S01", "--dry-run", "--out", str(tmp_path / "c")])
    assert done.value.code == 0
    assert "dry-run" in capsys.readouterr().out
