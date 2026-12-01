"""Pure diagnostics and remote-fix logic for ops-mock (no I/O; data-models.md §1).

Flags use the thresholds in data/seed/diag_rules.json (never hard-coded). Remote fixes change
the line state deterministically, then apply the service's seed `after.<action>` overrides.
"""

from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from kural.shared.models import (
    Diagnostics,
    DiagScope,
    DthDiag,
    LineDiag,
    RemoteActionName,
    RemoteParams,
    ServiceType,
    WifiDiag,
)

DEFAULT_RULES_PATH = Path(__file__).resolve().parents[3] / "data" / "seed" / "diag_rules.json"
QUIET_NEIGHBOURS = 2  # neighbours left on a channel after a Wi-Fi fix
BAND_DEFAULT_CHANNEL = {"5": 36, "2.4": 1}


class DiagRules(BaseModel):
    """Thresholds from diag_rules.json."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    optical_low_dbm: float
    optical_los_dbm: float
    wifi_congested_neighbours: int
    dth_weak_signal_pct: int


def load_rules(path: Path = DEFAULT_RULES_PATH) -> DiagRules:
    """Read and validate the diagnostic thresholds."""
    return DiagRules.model_validate(json.loads(path.read_text(encoding="utf-8")))


def line_diag(state: dict[str, Any], rules: DiagRules) -> LineDiag:
    """ONT status + optical level, flagged (los > offline > low_power > ok)."""
    status, rx = state.get("ont_status") or "online", state.get("optical_rx_dbm")
    if status == "los" or (rx is not None and rx <= rules.optical_los_dbm):
        flag = "los"
    elif status == "offline":
        flag = "offline"
    elif rx is not None and rx < rules.optical_low_dbm:
        flag = "low_power"
    else:
        flag = "ok"
    return LineDiag(ont_status=status, optical_rx_dbm=rx, flag=flag)


def wifi_diag(wifi: dict[str, Any], rules: DiagRules) -> WifiDiag:
    """Wi-Fi radio state, flagged (congested > weak_backhaul > ok)."""
    if wifi["neighbours_on_channel"] > rules.wifi_congested_neighbours:
        flag = "congested"
    elif wifi.get("mesh_backhaul") == "weak":
        flag = "weak_backhaul"
    else:
        flag = "ok"
    return WifiDiag(**{k: wifi.get(k) for k in WifiDiag.model_fields if k != "flag"}, flag=flag)


def dth_diag(dth: dict[str, Any], rules: DiagRules) -> DthDiag:
    """DTH signal and entitlement, flagged (entitlement > weak_signal > stb_fault > ok)."""
    if not dth["entitlement_ok"]:
        flag = "entitlement"
    elif dth["signal_quality_pct"] < rules.dth_weak_signal_pct:
        flag = "weak_signal"
    elif dth.get("stb_error"):
        flag = "stb_fault"
    else:
        flag = "ok"
    return DthDiag(**{k: dth.get(k) for k in DthDiag.model_fields if k != "flag"}, flag=flag)


def diagnose(
    service_id: str,
    service_type: ServiceType,
    state: dict[str, Any],
    scope: DiagScope,
    rules: DiagRules,
    now: datetime,
) -> Diagnostics:
    """Read-only diagnostics for the sections that apply to the service and scope."""
    line = wifi = dth = None
    if service_type == "ftth":
        if scope in ("line", "all"):
            line = line_diag(state, rules)
        if scope in ("wifi", "all") and state.get("wifi"):
            wifi = wifi_diag(state["wifi"], rules)
    elif scope in ("dth", "all") and state.get("dth"):
        dth = dth_diag(state["dth"], rules)
    parts = [p for p in (_line_text(line, rules), _wifi_text(wifi), _dth_text(dth)) if p]
    summary = "; ".join(parts) or f"No {scope} diagnostics for a {service_type} service"
    return Diagnostics(
        service_id=service_id, checked_at=now, line=line, wifi=wifi, dth=dth, summary_en=summary
    )


def _line_text(line: LineDiag | None, rules: DiagRules) -> str:
    if line is None:
        return ""
    rx = "no reading" if line.optical_rx_dbm is None else f"{line.optical_rx_dbm:g} dBm"
    return {
        "los": f"No optical signal at the ONT ({rx})",
        "offline": f"ONT offline (optical level {rx})",
        "low_power": f"Low optical power at the ONT ({rx}, below {rules.optical_low_dbm:g} dBm)",
        "ok": f"Line OK ({rx})",
    }[line.flag]


def _wifi_text(wifi: WifiDiag | None) -> str:
    if wifi is None:
        return ""
    where = f"{wifi.band} GHz channel {wifi.channel}"
    return {
        "congested": f"Wi-Fi {where} congested ({wifi.neighbours_on_channel} neighbours)",
        "weak_backhaul": f"Mesh node backhaul weak (Wi-Fi on {where})",
        "ok": f"Wi-Fi on {where}, {wifi.neighbours_on_channel} neighbours",
    }[wifi.flag]


def _dth_text(dth: DthDiag | None) -> str:
    if dth is None:
        return ""
    err = f", error {dth.stb_error}" if dth.stb_error else ""
    return {
        "entitlement": f"DTH entitlement missing{err}",
        "weak_signal": f"DTH signal weak ({dth.signal_quality_pct}%{err})",
        "stb_fault": f"DTH signal and entitlement OK but STB error {dth.stb_error} remains",
        "ok": f"DTH OK (signal {dth.signal_quality_pct}%)",
    }[dth.flag]


def apply_action(
    state: dict[str, Any], action: RemoteActionName, params: RemoteParams, rules: DiagRules
) -> tuple[dict[str, Any], str]:
    """New line state after a remote fix, plus a one-line detail. Input is not mutated."""
    new = copy.deepcopy(state)
    detail = _default_effect(new, action, params, rules)
    for key, value in ((new.get("after") or {}).get(action) or {}).items():
        if isinstance(value, dict) and isinstance(new.get(key), dict):
            new[key].update(value)
        else:
            new[key] = value
    return new, detail


def _default_effect(
    s: dict[str, Any], action: RemoteActionName, params: RemoteParams, rules: DiagRules
) -> str:
    if action in ("change_wifi_channel", "set_wifi_band"):
        wifi = s.setdefault("wifi", {"clients": 0}) or {"clients": 0}
        s["wifi"] = wifi
        wifi["band"] = params.band
        wifi["channel"] = params.channel or BAND_DEFAULT_CHANNEL[params.band]
        wifi["neighbours_on_channel"] = QUIET_NEIGHBOURS
        return f"Wi-Fi moved to {wifi['band']} GHz channel {wifi['channel']}"
    if action == "reboot_ont":
        if s.get("ont_status") == "offline":
            s["ont_status"] = "online"
        if s.get("ont_status") == "los":
            return "ONT rebooted; LOS remains (fibre fault, needs a field fix)"
        return "ONT rebooted"
    if action == "reprovision_ont":
        rx = s.get("optical_rx_dbm")
        if rx is not None and rx > rules.optical_los_dbm:
            s["ont_status"] = "online"
            return "ONT reprovisioned"
        return "ONT reprovisioned; no optical signal, still down"
    # resync_dth_entitlement
    dth = s.get("dth") or {}
    dth["entitlement_ok"] = True
    if dth.get("stb_error") == "E-16":
        dth["stb_error"] = None
    s["dth"] = dth
    return "DTH entitlement resynced"
