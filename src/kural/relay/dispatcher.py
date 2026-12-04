"""ToolDispatcher (T11): route read tools, validate args, time out, never raise into Live.

Result shapes follow contracts/data-models.md §2; errors use `{"error", "instruction"}` so the
model can tell the engineer what happened. Write tools (propose_*/confirm_action) are handled
only when a ConfirmationGuard is wired; otherwise they get a clear "not available yet" error.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from kural.relay.adapters.base import AdapterError
from kural.relay.metrics import current_turn
from kural.relay.tools import TurnContext

log = logging.getLogger("kural.relay.tools")

INSTRUCTIONS = {
    "invalid_arguments": "Ask the engineer for the missing or unclear detail, then try again.",
    "unknown_tool": "That tool does not exist; answer without it or say you can't do that.",
    "not_found": "Tell the engineer that ID was not found and ask them to repeat it.",
    "timeout": "Say the system is slow right now and offer to try again.",
    "backend_unavailable": "Apologise briefly; the system is unavailable, offer to retry.",
    "not_available_yet": "Say you can't do that action yet; offer to help another way.",
}
WRITE_TOOLS = {"propose_service_request", "propose_remote_fix", "confirm_action"}


class Handler(Protocol):
    name: str
    args_model: type[BaseModel]

    async def run(self, args: Any, ctx: TurnContext) -> dict[str, Any]: ...


def error(code: str, detail: str | None = None) -> dict[str, Any]:
    """Contract error shape (data-models §2 'any tool error')."""
    out: dict[str, Any] = {"error": code, "instruction": INSTRUCTIONS[code]}
    if detail:
        out["detail"] = detail[:200]
    return out


class Dispatcher:
    """Runs one tool call per `handle`; every failure becomes an error dict."""

    def __init__(self, handlers: list[Handler], timeout_s: float) -> None:
        self.handlers = {h.name: h for h in handlers}
        self.timeout_s = timeout_s

    async def handle(self, name: str, args: dict[str, Any], ctx: TurnContext) -> dict[str, Any]:
        handler = self.handlers.get(name)
        if handler is None:
            return error("not_available_yet" if name in WRITE_TOOLS else "unknown_tool", name)
        try:
            parsed = handler.args_model.model_validate(args)
        except ValidationError as exc:
            fields = ", ".join(str(e["loc"][0]) for e in exc.errors() if e["loc"])
            return error("invalid_arguments", fields or None)
        log.info("tool call", extra={"fields": call_fields(name, parsed, ctx)})
        t0 = time.perf_counter()
        budget = getattr(handler, "timeout_s", None) or self.timeout_s  # writes get longer
        token = current_turn.set(ctx.metrics)  # adapters add their time to this turn (T13)
        try:
            return await asyncio.wait_for(handler.run(parsed, ctx), budget)
        except TimeoutError:
            return error("timeout", f"{name} > {budget:.0f} s")
        except AdapterError as exc:
            code = {"not_found": "not_found", "validation": "invalid_arguments"}.get(
                exc.code, "backend_unavailable"
            )
            return error(code, exc.message)
        except Exception:  # a bug or an unexpected backend failure: log it, keep the turn alive
            log.exception("tool handler failed", extra={"tool": name, "session_id": ctx.session_id})  # noqa: E501
            return error("backend_unavailable")
        finally:
            ctx.tool_ms[name] = round((time.perf_counter() - t0) * 1000, 1)
            current_turn.reset(token)


def call_fields(name: str, args: BaseModel, ctx: TurnContext) -> dict[str, Any]:
    """Log fields for one call: IDs and arg names only, never query text (it echoes speech)."""
    from kural.relay.tool_handlers.ids import cabinet_id, service_id

    raw = args.model_dump(exclude_none=True)
    fields: dict[str, Any] = {
        "session_id": ctx.session_id, "turn": ctx.turn, "hop": "tool", "tool": name,
        "arg_names": sorted(raw),
    }  # fmt: skip
    if "service_id" in raw:
        fields["service_id"] = service_id(raw["service_id"])
    if "cabinet_id" in raw:
        fields["cabinet_id"] = cabinet_id(raw["cabinet_id"])
    return fields


def build_dispatcher(
    retriever: Any,
    sr: Any,
    stock: Any,
    netops: Any,
    timeout_s: float,
    incidents: Any = None,
    incidents_max: int = 2,
    incidents_max_age_days: int = 90,
    guard: Any = None,
    write_timeout_s: float = 10.0,
) -> Dispatcher:
    """The five read tools (T11) and, with a guard, the three write tools (T12)."""
    from kural.relay.tool_handlers.knowledge import KnowledgeHandler
    from kural.relay.tool_handlers.network import DiagnosticsHandler, ServiceHandler
    from kural.relay.tool_handlers.stock import OpenRequestsHandler, StockHandler

    return Dispatcher(
        [
            KnowledgeHandler(retriever),
            ServiceHandler(netops, incidents, incidents_max, incidents_max_age_days),
            DiagnosticsHandler(netops),
            StockHandler(stock, netops),
            OpenRequestsHandler(sr),
            *_write_handlers(guard, write_timeout_s),
        ],
        timeout_s,
    )


def _write_handlers(guard: Any, timeout_s: float) -> list[Any]:
    """propose_* / confirm_action, only when a ConfirmationGuard is wired (CLAUDE.md §8)."""
    if guard is None:
        return []
    from kural.relay.tool_handlers.actions import (
        ConfirmActionHandler,
        ProposeRemoteFixHandler,
        ProposeServiceRequestHandler,
    )

    handlers = [ProposeServiceRequestHandler(guard), ProposeRemoteFixHandler(guard),
                ConfirmActionHandler(guard)]  # fmt: skip
    for h in handlers:
        h.timeout_s = timeout_s
    return handlers
