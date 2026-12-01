"""Deterministic seed data for Firestore (T04a): services, line state, van stock, diag rules.

Built in plain Python from `handoff/mock-data-spec.md` §1–4, decision 25 (area/cabinet map,
DTH ID range, new parts) and `data/spec/scenarios.yaml`, so every scenario finds exactly the
state it describes. No LLM, no randomness: the same spec always gives the same JSON.
"""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import yaml

ZONE = "CHS"
AREA_CABINETS = {  # decision 25
    "Adyar": ("CAB-C11", "CAB-C12"),
    "Velachery": ("CAB-C13", "CAB-C14"),
    "Guindy": ("CAB-C15", "CAB-C16"),
}
CABINET_AREA = {cab: area for area, cabs in AREA_CABINETS.items() for cab in cabs}
FTTH_IDS = [f"SVC-{n}" for n in range(88101, 88123)]  # 22 FTTH services
DTH_IDS = [f"SVC-{n}" for n in range(88123, 88131)]  # 8 DTH services (decision 25)
# FTTH services per street cabinet (22 in total). C14 carries the 9 services on the faulty
# splitter (S01 root cause) and C16 the six customers offline after the feeder cut (S06).
CABINET_SIZES = {"CAB-C11": 2, "CAB-C12": 2, "CAB-C13": 2, "CAB-C14": 9, "CAB-C15": 1, "CAB-C16": 6}
FTTH_PLANS = ("Fibre 100", "Fibre 300", "Fibre 500")
DTH_PLANS = ("DTH HD Basic", "DTH HD Plus")
DIAG_RULES = {  # mock-data-spec §3; the SOPs must state the same thresholds
    "optical_low_dbm": -27,
    "optical_los_dbm": -30,
    "wifi_congested_neighbours": 10,
    "dth_weak_signal_pct": 40,
}

LINE_KEYS = ("ont_status", "optical_rx_dbm")
WIFI_KEYS = ("band", "channel", "neighbours_on_channel", "clients", "mesh_backhaul")
DTH_KEYS = ("signal_quality_pct", "entitlement_ok", "stb_error")

# part_no: (name, name_ta, compatible service types). Generic, fictional parts only.
PARTS: dict[str, tuple[str, str, list[str]]] = {
    "ONT-GPON": ("GPON dual-band ONT", "ஜிபான் ONT", ["ftth"]),
    "MESH-NODE": ("Dual-band mesh node", "மெஷ் நோட்", ["ftth"]),
    "PATCH-SCAPC-3M": ("SC/APC patch cord 3 m", "பேட்ச் கார்டு 3 மீ", ["ftth"]),
    "PATCH-SCAPC-10M": ("SC/APC patch cord 10 m", "பேட்ச் கார்டு 10 மீ", ["ftth"]),
    "DROP-FIBRE-50M": ("Drop fibre 50 m", "டிராப் ஃபைபர் 50 மீ", ["ftth"]),
    "FAST-CONN-SCAPC": ("SC/APC fast connector", "ஃபாஸ்ட் கனெக்டர்", ["ftth"]),
    "SPLICE-SLEEVE": ("Fusion splice sleeve", "ஸ்ப்ளைஸ் ஸ்லீவ்", ["ftth"]),
    "SPLITTER-1X8": ("1x8 PLC splitter", "1x8 ஸ்ப்ளிட்டர்", ["ftth"]),
    "PSU-12V": ("Power adapter 12 V", "பவர் அடாப்டர் 12 V", ["ftth"]),
    "STB-HD": ("HD set-top box", "HD செட்-டாப் பாக்ஸ்", ["dth"]),
    "STB-4K": ("4K set-top box", "4K செட்-டாப் பாக்ஸ்", ["dth"]),
    "LNB-UNIV": ("Universal LNB", "யுனிவர்சல் LNB", ["dth"]),
    "DISH-60": ("60 cm dish", "60 செ.மீ டிஷ்", ["dth"]),
    "RG6-CABLE": ("RG6 coaxial cable (per m)", "RG6 கேபிள்", ["dth"]),
    "F-CONNECTOR": ("F-connector", "F-கனெக்டர்", ["dth"]),
    "STB-REMOTE": ("STB remote", "STB ரிமோட்", ["dth"]),
}
# Quantities per location (4 rows at 0 to test "out of stock -> lead time / store").
STOCK: dict[str, dict[str, int]] = {
    "VAN-07": {  # fibre van
        "ONT-GPON": 2, "MESH-NODE": 3, "PATCH-SCAPC-3M": 6, "PATCH-SCAPC-10M": 4,
        "DROP-FIBRE-50M": 0, "FAST-CONN-SCAPC": 15, "SPLICE-SLEEVE": 30, "SPLITTER-1X8": 2,
        "PSU-12V": 3,
    },
    "VAN-11": {  # DTH van
        "STB-HD": 0, "STB-4K": 1, "LNB-UNIV": 4, "DISH-60": 2, "RG6-CABLE": 60,
        "F-CONNECTOR": 20, "STB-REMOTE": 5,
    },
    "VAN-15": {  # mixed van
        "ONT-GPON": 1, "MESH-NODE": 0, "PATCH-SCAPC-3M": 4, "SPLICE-SLEEVE": 24,
        "FAST-CONN-SCAPC": 10, "STB-HD": 1, "LNB-UNIV": 2, "F-CONNECTOR": 12,
    },
    "STORE-CHS": {  # zone store: every part
        "ONT-GPON": 20, "MESH-NODE": 10, "PATCH-SCAPC-3M": 50, "PATCH-SCAPC-10M": 30,
        "DROP-FIBRE-50M": 12, "FAST-CONN-SCAPC": 100, "SPLICE-SLEEVE": 200, "SPLITTER-1X8": 8,
        "PSU-12V": 15, "STB-HD": 6, "STB-4K": 0, "LNB-UNIV": 10, "DISH-60": 6,
        "RG6-CABLE": 500, "F-CONNECTOR": 150, "STB-REMOTE": 20,
    },
}  # fmt: skip
STORE = "STORE-CHS"
VAN_RESTOCK_DAYS = 1  # empty van: the store can send one next day
STORE_PICKUP_DAYS = 1  # from the store to the field
STORE_REORDER_DAYS = 5  # store out of stock: supplier reorder


def load_scenarios(path: Path) -> list[dict[str, Any]]:
    """Scenarios from data/spec/scenarios.yaml."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError(f"{path}: expected a list of scenarios")
    return data


def _scenario_services(scenarios: list[dict]) -> dict[str, dict]:
    """service_id -> scenario (each scenario pins one service)."""
    return {s["service_id"]: s for s in scenarios if s.get("service_id")}


def assign_cabinets(scenarios: list[dict]) -> dict[str, str]:
    """FTTH service_id -> cabinet: scenario pins first, then the rest in ID order."""
    pinned = {
        s["service_id"]: s["cabinet_id"]
        for s in scenarios
        if s.get("cabinet_id") and s.get("service_id") in FTTH_IDS
    }
    assignment = dict(pinned)
    free = [sid for sid in FTTH_IDS if sid not in pinned]
    for cabinet, size in CABINET_SIZES.items():
        taken = sum(1 for c in pinned.values() if c == cabinet)
        if taken > size:
            raise ValueError(f"{cabinet}: {taken} pinned services but only {size} slots")
        for _ in range(size - taken):
            assignment[free.pop(0)] = cabinet
    if free:
        raise ValueError(f"unassigned FTTH services: {free}")
    return assignment


def assign_dth_areas(scenarios: list[dict]) -> dict[str, str]:
    """DTH service_id -> area: scenario pins first, then round-robin over the areas."""
    pinned = {s["service_id"]: s["area"] for s in scenarios if s.get("service_id") in DTH_IDS}
    areas = list(AREA_CABINETS)
    out, i = {}, 0
    for sid in DTH_IDS:
        if sid in pinned:
            out[sid] = pinned[sid]
        else:
            out[sid] = areas[i % len(areas)]
            i += 1
    return out


def _has_mesh(index: int, sid: str, pinned: dict[str, dict]) -> bool:
    """Every 4th FTTH service has a mesh node, plus any scenario that is about one."""
    expect = ((pinned.get(sid) or {}).get("diagnostics") or {}).get("expect") or {}
    return index % 4 == 0 or "mesh_backhaul" in expect


def build_services(scenarios: list[dict]) -> list[dict]:
    """30 services (mock-data-spec §1); devices carry no customer data."""
    pinned = _scenario_services(scenarios)
    cabinets, dth_areas = assign_cabinets(scenarios), assign_dth_areas(scenarios)
    services = []
    for i, sid in enumerate(FTTH_IDS):
        num = sid.removeprefix("SVC-")
        devices = [{"device_id": f"ONT-{num}", "kind": "ont", "model": "GPON dual-band ONT"}]
        if _has_mesh(i, sid, pinned):
            mesh = {"device_id": f"MESH-{num}", "kind": "mesh", "model": "Dual-band mesh node"}
            devices.append(mesh)
        cab = cabinets[sid]
        services.append(_service(sid, "ftth", FTTH_PLANS[i % 3], CABINET_AREA[cab], cab, devices))
    for i, sid in enumerate(DTH_IDS):
        num = sid.removeprefix("SVC-")
        devices = [
            {"device_id": f"STB-{num}", "kind": "stb", "model": "HD set-top box"},
            {"device_id": f"LNB-{num}", "kind": "lnb", "model": "Universal LNB"},
            {"device_id": f"DISH-{num}", "kind": "dish", "model": "60 cm dish"},
        ]
        services.append(_service(sid, "dth", DTH_PLANS[i % 2], dth_areas[sid], None, devices))
    _check_scenario_fields(services, pinned)
    return services


def _service(sid: str, stype: str, plan: str, area: str, cab: str | None, devices: list) -> dict:
    return {
        "service_id": sid, "service_type": stype, "plan": plan, "zone": ZONE, "area": area,
        "cabinet_id": cab, "status": "active", "devices": devices,
    }  # fmt: skip


def _check_scenario_fields(services: list[dict], pinned: dict[str, dict]) -> None:
    """Fail loudly if the seed contradicts a scenario's area or cabinet."""
    by_id = {s["service_id"]: s for s in services}
    for sid, scen in pinned.items():
        svc = by_id.get(sid)
        if svc is None:
            raise ValueError(f"{scen['id']}: {sid} is outside the seed range")
        for key in ("area", "cabinet_id"):
            if key in scen and scen[key] != svc[key]:
                raise ValueError(f"{scen['id']}: {key} {scen[key]!r} != seed {svc[key]!r}")


def _healthy_ftth(i: int, mesh: bool) -> dict:
    band = "2.4" if i % 3 == 0 else "5"
    channel = (1, 6, 11)[i % 3] if band == "2.4" else (36, 40, 44, 48)[i % 4]
    wifi = {
        "band": band, "channel": channel, "neighbours_on_channel": 2 + i % 5,
        "clients": 3 + i % 6, "mesh_backhaul": "ok" if mesh else None,
    }  # fmt: skip
    rx = round(-17.5 - (i % 6) * 0.9, 1)
    return {"ont_status": "online", "optical_rx_dbm": rx, "wifi": wifi, "dth": None}


def _healthy_dth(i: int) -> dict:
    dth = {"signal_quality_pct": 68 + (i % 5) * 4, "entitlement_ok": True, "stb_error": None}
    return {"ont_status": None, "optical_rx_dbm": None, "wifi": None, "dth": dth}


def _apply_expect(state: dict, expect: dict) -> None:
    """Write a scenario's diagnostics.expect values into the matching state section."""
    for key, value in expect.items():
        if key in LINE_KEYS:
            state[key] = value
        elif key in WIFI_KEYS:
            state["wifi"][key] = value
        elif key in DTH_KEYS:
            state["dth"][key] = value
        elif key != "flag":  # flags are derived by ops-mock, never stored
            raise ValueError(f"unknown diagnostics key {key!r}")


def _after_hints(action: dict | None) -> dict | None:
    """Remote-fix overrides from a scenario's post_check (e.g. S05: E-16 stays after resync)."""
    if not action or action.get("type") != "remote_fix":
        return None
    post = {k: v for k, v in (action.get("post_check") or {}).items() if k != "flag"}
    if not post:
        return None
    hint: dict[str, Any] = {}
    for key, value in post.items():
        section = "wifi" if key in WIFI_KEYS else "dth" if key in DTH_KEYS else None
        if section:
            hint.setdefault(section, {})[key] = value
        else:
            hint[key] = value
    return {action["action"]: hint}


def _cabinet_outages(scenarios: list[dict]) -> dict[str, dict]:
    """Cabinet -> line values for cabinet-level LOS scenarios (one cabinet SR, S01/S06)."""
    out = {}
    for s in scenarios:
        expect = (s.get("diagnostics") or {}).get("expect") or {}
        action = s.get("action") or {}
        cab = action.get("cabinet_id") if isinstance(action, dict) else None
        if cab and expect.get("ont_status") == "los":
            out[cab] = {k: expect[k] for k in LINE_KEYS if k in expect}
    return out


def build_line_state(services: list[dict], scenarios: list[dict]) -> list[dict]:
    """One mock_line_state doc per service: healthy, then cabinet outages, then scenarios."""
    pinned = _scenario_services(scenarios)
    outages = _cabinet_outages(scenarios)
    states = []
    ftth_i = dth_i = 0
    for svc in services:
        sid = svc["service_id"]
        if svc["service_type"] == "ftth":
            mesh = any(d["kind"] == "mesh" for d in svc["devices"])
            state = _healthy_ftth(ftth_i, mesh)
            ftth_i += 1
            state.update(copy.deepcopy(outages.get(svc["cabinet_id"], {})))
        else:
            state = _healthy_dth(dth_i)
            dth_i += 1
        scen = pinned.get(sid)
        if scen:
            _apply_expect(state, (scen.get("diagnostics") or {}).get("expect") or {})
            action = scen.get("action") if isinstance(scen.get("action"), dict) else None
            after = _after_hints(action)
            if after:
                state["after"] = after
        states.append({"service_id": sid, **state})
    return states


def build_van_stock(scenarios: list[dict]) -> list[dict]:
    """~40 stock rows; scenario stock checks must hold exactly (asserted, not patched)."""
    rows = []
    for location, parts in STOCK.items():
        for part_no, qty in parts.items():
            name, name_ta, compat = PARTS[part_no]
            rows.append({
                "part_no": part_no, "name": name, "name_ta": name_ta, "qty": qty,
                "location": location, "compatible_service_types": compat,
                "lead_time_days": _lead_time(location, qty),
            })  # fmt: skip
    _check_stock(rows, scenarios)
    return rows


def _lead_time(location: str, qty: int) -> int:
    if location == STORE:
        return STORE_PICKUP_DAYS if qty > 0 else STORE_REORDER_DAYS
    return 0 if qty > 0 else VAN_RESTOCK_DAYS


def _check_stock(rows: list[dict], scenarios: list[dict]) -> None:
    index = {(r["location"], r["part_no"]): r for r in rows}
    for s in scenarios:
        check = s.get("stock_check")
        if not check:
            continue
        row = index.get((check["location"], check["part_no"]))
        if row is None or row["qty"] != check["expected_qty"]:
            raise ValueError(f"{s['id']}: stock_check {check} does not match the seed")
        fallback = check.get("fallback")
        if fallback:
            alt = index.get((fallback["location"], check["part_no"]))
            if not alt or alt["qty"] < 1 or alt["lead_time_days"] != fallback["lead_time_days"]:
                raise ValueError(f"{s['id']}: fallback {fallback} does not match the seed")


def build_all(spec: Path) -> dict[str, Any]:
    """All four seed files, keyed by file stem."""
    scenarios = load_scenarios(spec)
    services = build_services(scenarios)
    return {
        "services": services,
        "line_state": build_line_state(services, scenarios),
        "van_stock": build_van_stock(scenarios),
        "diag_rules": dict(DIAG_RULES),
    }
