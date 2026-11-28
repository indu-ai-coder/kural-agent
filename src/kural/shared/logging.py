"""Structured JSON logging with context binding (session_id, turn, hop, ...).

Usage:
    log = get_logger(__name__)
    with bound(session_id="s1", turn=3):
        log.info("tool done", extra={"fields": {"hop": "retrieval", "ms": 182}})

Never log raw audio, tokens or secrets (CLAUDE.md §7).
"""

from __future__ import annotations

import json
import logging
import sys
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar, Token
from datetime import UTC, datetime
from typing import Any

_context: ContextVar[Mapping[str, Any] | None] = ContextVar("kural_log_context", default=None)
_RESERVED = {"ts", "level", "logger", "msg"}


def _ctx() -> Mapping[str, Any]:
    return _context.get() or {}


def bind(**fields: Any) -> Token[Mapping[str, Any] | None]:
    """Add fields to the logging context of the current task; returns a token for unbind()."""
    return _context.set({**_ctx(), **fields})


def unbind(token: Token[Mapping[str, Any] | None]) -> None:
    """Restore the logging context saved by bind()."""
    _context.reset(token)


@contextmanager
def bound(**fields: Any) -> Iterator[None]:
    """Context manager form of bind()/unbind()."""
    token = bind(**fields)
    try:
        yield
    finally:
        unbind(token)


def current_context() -> dict[str, Any]:
    """A copy of the fields currently bound."""
    return dict(_ctx())


class JsonFormatter(logging.Formatter):
    """One JSON object per line: ts, level, logger, msg, bound context and extra fields."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for key, value in {**_ctx(), **getattr(record, "fields", {})}.items():
            payload[f"_{key}" if key in _RESERVED else key] = value
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


_configured = False


def configure_logging(level: str = "INFO") -> None:
    """Install the JSON handler on the `kural` logger once."""
    global _configured
    root = logging.getLogger("kural")
    root.setLevel(level)
    if _configured:
        return
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root.addHandler(handler)
    root.propagate = False
    _configured = True


def get_logger(name: str) -> logging.Logger:
    """Logger under the `kural` namespace; output is JSON once configure_logging() ran."""
    return logging.getLogger(name if name.startswith("kural") else f"kural.{name}")
