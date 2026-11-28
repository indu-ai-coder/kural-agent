"""JSON logging with bound context."""

from __future__ import annotations

import json
import logging

from kural.shared.logging import JsonFormatter, bind, bound, current_context, get_logger, unbind


def _format(logger: logging.Logger, msg: str, **extra: object) -> dict:
    record = logger.makeRecord(logger.name, logging.INFO, __file__, 1, msg, (), None, extra=extra)
    return json.loads(JsonFormatter().format(record))


def test_json_line_has_core_fields() -> None:
    out = _format(get_logger("test"), "hello")
    assert out["msg"] == "hello" and out["level"] == "INFO" and out["logger"] == "kural.test"
    assert "ts" in out


def test_bound_context_and_extra_fields() -> None:
    log = get_logger("kural.relay")
    with bound(session_id="s1", turn=3):
        out = _format(log, "tool done", fields={"hop": "retrieval", "ms": 182})
    assert out["session_id"] == "s1" and out["turn"] == 3
    assert out["hop"] == "retrieval" and out["ms"] == 182
    assert "session_id" not in current_context()


def test_bind_unbind_and_reserved_keys() -> None:
    token = bind(msg="clash")
    try:
        out = _format(get_logger("x"), "real")
    finally:
        unbind(token)
    assert out["msg"] == "real" and out["_msg"] == "clash"
