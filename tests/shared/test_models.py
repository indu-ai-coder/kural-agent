"""Models: round-trips, domain rules and field-for-field parity with contracts/."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from pydantic import TypeAdapter, ValidationError

from kural.shared import models as m

NOW = datetime(2026, 11, 28, 10, 0, tzinfo=UTC)


# ------------------------------------------------------------------ round-trips
def _roundtrip(model: type, data: dict) -> None:
    obj = model.model_validate(data)
    again = model.model_validate_json(obj.model_dump_json())
    assert again == obj


def test_service_request_create_roundtrip() -> None:
    _roundtrip(
        m.ServiceRequestCreate,
        {
            "cabinet_id": "CAB-C14",
            "team": "fibre",
            "priority": "P1",
            "summary_en": "Splitter fault, 9 services in LOS",
            "parts": [{"part_no": "SPLITTER-1X8", "qty": 1}],
            "created_by": "user-abcdef123456",
        },
    )


def test_service_request_needs_service_or_cabinet() -> None:
    with pytest.raises(ValidationError, match="service_id or cabinet_id"):
        m.ServiceRequestCreate(team="noc", priority="P3", summary_en="x", created_by="u")


def test_remote_action_create_roundtrip() -> None:
    _roundtrip(
        m.RemoteActionCreate,
        {
            "action": "change_wifi_channel",
            "params": {"band": "5", "channel": 36},
            "reason_en": "2.4 GHz channel 6 congested",
            "created_by": "user-abcdef123456",
        },
    )


def test_remote_action_rejects_unknown_action() -> None:
    with pytest.raises(ValidationError):
        m.RemoteActionCreate(action="factory_reset", reason_en="x", created_by="u")


def test_pending_action_roundtrip_and_id_pattern() -> None:
    data = {
        "confirmation_id": "ca_ABCdef123456",
        "session_id": "s1",
        "uid_hash": "abcdef123456",
        "action_type": "remote_fix",
        "payload": {"service_id": "SVC-88213"},
        "readback_text": "Change Wi-Fi to 5 GHz channel 36. Confirm?",
        "propose_turn": 2,
        "expires_at": NOW + timedelta(seconds=120),
        "created_at": NOW,
        "post_check": {"flag": "ok", "summary_en": "5 GHz ch 36, 2 neighbours"},
    }
    _roundtrip(m.PendingAction, data)
    with pytest.raises(ValidationError):
        m.PendingAction.model_validate({**data, "confirmation_id": "ca_short"})


def test_refused_is_not_a_stored_status() -> None:
    with pytest.raises(ValidationError):
        m.PendingAction.model_validate(
            {
                "confirmation_id": "ca_ABCdef123456",
                "session_id": "s",
                "uid_hash": "abcdef123456",
                "action_type": "create_service_request",
                "payload": {},
                "readback_text": "r",
                "propose_turn": 1,
                "expires_at": NOW,
                "created_at": NOW,
                "status": "refused",
            }
        )


def test_get_service_related_incidents_are_optional_and_dated() -> None:
    base = {"service_id": "SVC-88107", "service_type": "ftth", "plan": "p", "area": "a",
            "cabinet_id": "CAB-C14", "devices": [], "open_requests": 0}  # fmt: skip
    assert m.GetServiceResult.model_validate(base).related_incidents == []  # additive
    item = {
        "chunk_id": "CHAT-20261118-NOC#001",
        "source_type": "chat",
        "title": "t",  # fmt: skip
        "lang": "ta",
        "snippet": "s",
        "safety_critical": False,
        "date": "2026-11-18",
    }
    _roundtrip(
        m.GetServiceResult, base | {"related_incidents": [item], "related_incidents_note": "n"}
    )
    with pytest.raises(ValidationError):
        m.RelatedIncident.model_validate({k: v for k, v in item.items() if k != "date"})


def test_tool_results() -> None:
    _roundtrip(m.ProposeResult, {"confirmation_id": "ca_ABCdef123456", "readback_text": "r"})
    _roundtrip(
        m.CommittedResult,
        {
            "external_id": "RA-0007",
            "backend": "mock",
            "post_check": {"flag": "ok", "summary_en": "fixed"},
        },
    )
    _roundtrip(m.RefusedResult, {"reason": "no_explicit_confirmation", "instruction": "again"})
    _roundtrip(
        m.Diagnostics,
        {
            "service_id": "SVC-88107",
            "checked_at": NOW,
            "line": {"ont_status": "los", "optical_rx_dbm": -31.2, "flag": "los"},
            "summary_en": "No optical signal at the ONT",
        },
    )


def test_tool_args_ignore_extra_fields_from_llm() -> None:
    args = m.SearchKnowledgeArgs.model_validate(
        {"query_original": "ONT la LOS", "query_en": "ONT LOS", "confidence": 0.9}
    )
    assert not hasattr(args, "confidence")


# ------------------------------------------------------------------ WS protocol parity
def _ws_defs(repo_root: Path) -> dict:
    return json.loads((repo_root / "contracts/ws-protocol.schema.json").read_text("utf-8"))["$defs"]


def test_every_ws_def_has_a_model(repo_root: Path) -> None:
    assert set(_ws_defs(repo_root)) == set(m.WS_MODELS)


def test_ws_model_fields_match_schema(repo_root: Path) -> None:
    for name, spec in _ws_defs(repo_root).items():
        model = m.WS_MODELS[name]
        assert set(model.model_fields) == set(spec["properties"]), name
        required = {f for f, info in model.model_fields.items() if info.is_required()}
        assert required == set(spec.get("required", [])) - {"type"}, name


@pytest.mark.parametrize(
    "payload",
    [
        {"type": "start", "id_token": "tok", "client_info": {"ua": "x", "lang_hint": "ta"}},
        {"type": "text", "text": "ok confirm"},
        {"type": "vad_end", "t_client_ms": 1234.5},
        {"type": "playback_started", "turn_id": 2, "t_client_ms": 2000.0},
        {"type": "ui_decision", "confirmation_id": "ca_ABCdef123456", "decision": "confirm"},
        {"type": "stop"},
    ],
)
def test_client_messages_parse_by_type(payload: dict) -> None:
    msg = TypeAdapter(m.ClientMessage).validate_python(payload)
    assert msg.type == payload["type"]


@pytest.mark.parametrize(
    "payload",
    [
        {
            "type": "ready",
            "session_id": "s1",
            "backends": {"sr": "sheets", "stock": "mock", "netops": "mock"},
        },
        {
            "type": "transcript",
            "turn_id": 1,
            "role": "user",
            "text": "Wi-Fi slow",
            "final": True,
            "lang": "tanglish",
        },
        {"type": "interrupted", "turn_id": 1},
        {"type": "turn_complete", "turn_id": 1},
        {"type": "tool", "turn_id": 1, "name": "run_diagnostics", "status": "ok", "ms": 212},
        {
            "type": "citations",
            "turn_id": 1,
            "items": [
                {
                    "chunk_id": "SOP-WIFI-03#001",
                    "source_type": "sop",
                    "title": "Slow Wi-Fi",
                    "lang": "en",
                    "snippet": "Over 10 networks: use 5 GHz",
                }
            ],
        },
        {
            "type": "action_update",
            "confirmation_id": "ca_ABCdef123456",
            "action_type": "remote_fix",
            "status": "committed",
            "external_id": "RA-0007",
            "backend": "mock",
            "post_check": {"flag": "ok", "summary_en": "fixed"},
        },
        {"type": "latency", "turn_id": 1, "ttfa_ms": 910, "hops": {"retrieval_ms": 180}},
        {"type": "reconnecting", "attempt": 2},
        {"type": "error", "code": "4401", "message": "auth failed"},
        {"type": "resume_update", "handle": "h1"},
        {"type": "go_away", "time_left_ms": 5000},
    ],
)
def test_server_messages_roundtrip(payload: dict) -> None:
    adapter = TypeAdapter(m.ServerMessage)
    msg = adapter.validate_python(payload)
    assert adapter.validate_json(adapter.dump_json(msg)) == msg


def test_client_message_rejects_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        TypeAdapter(m.ClientMessage).validate_python({"type": "stop", "x": 1})


# ------------------------------------------------------------------ tools.json parity
def _tool_decls(repo_root: Path) -> list[dict]:
    decls = []
    for name in ("tools.json", "tools_stretch.json"):
        data = json.loads((repo_root / "contracts" / name).read_text("utf-8"))
        decls += data["function_declarations"]
    return decls


def test_tool_args_match_tools_json(repo_root: Path) -> None:
    decls = _tool_decls(repo_root)
    assert {d["name"] for d in decls} == set(m.TOOL_ARGS)
    for decl in decls:
        model = m.TOOL_ARGS[decl["name"]]
        params = decl["parameters"]
        assert set(model.model_fields) == set(params.get("properties", {})), decl["name"]
        required = {f for f, info in model.model_fields.items() if info.is_required()}
        assert required == set(params.get("required", [])), decl["name"]


# ------------------------------------------------------------------ OpenAPI parity
def _openapi_schemas(text: str) -> dict[str, tuple[set[str], set[str]]]:
    """Tiny indentation-based reader for components.schemas (no YAML dependency).

    Returns name -> (property names, required names) for schemas with direct properties.
    """
    lines = text.split("components:", 1)[1].splitlines()
    out: dict[str, tuple[set[str], set[str]]] = {}
    name = None
    in_props = False
    for line in lines:
        if re.match(r"^ {4}(\w+):\s*$", line):
            name, in_props = re.match(r"^ {4}(\w+):", line).group(1), False
            out[name] = (set(), set())
        elif name and (req := re.match(r"^ {6}required: \[(.*)\]", line)):
            out[name][1].update(x.strip() for x in req.group(1).split(",") if x.strip())
        elif name and re.match(r"^ {6}properties:\s*$", line):
            in_props = True
        elif name and in_props and (prop := re.match(r"^ {8}(\w+):", line)):
            out[name][0].add(prop.group(1))
        elif re.match(r"^ {6}\S", line):
            in_props = False
    return out


def test_openapi_schemas_have_models(repo_root: Path) -> None:
    schemas = _openapi_schemas((repo_root / "contracts/ops-mock.openapi.yaml").read_text("utf-8"))
    assert schemas, "parser found no schemas"
    for name, (props, required) in schemas.items():
        model = getattr(m, name)
        if props:
            assert set(model.model_fields) == props, name
            req = {f for f, info in model.model_fields.items() if info.is_required()}
            assert req == required, name
