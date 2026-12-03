"""get_service and run_diagnostics → NetworkOpsAdapter (reads only; execute is guard-only)."""

from __future__ import annotations

import logging
from typing import Any

from kural.relay.adapters.base import NetworkOpsAdapter
from kural.relay.incidents import IncidentIndex, pick_incidents
from kural.relay.retriever import to_item
from kural.relay.tool_handlers.ids import service_id
from kural.relay.tool_handlers.knowledge import citation
from kural.relay.tools import TurnContext
from kural.shared.models import CitationsMsg, GetServiceArgs, RunDiagnosticsArgs

log = logging.getLogger("kural.relay.tools")

SERVICE_FIELDS = (
    "service_id", "service_type", "plan", "area", "cabinet_id", "devices", "open_requests",
)  # fmt: skip


class ServiceHandler:
    name = "get_service"
    args_model = GetServiceArgs

    def __init__(
        self,
        netops: NetworkOpsAdapter,
        incidents: IncidentIndex | None = None,
        incidents_max: int = 2,
        snippet_words: int = 120,
    ) -> None:
        self.netops = netops
        self.incidents = incidents
        self.incidents_max = incidents_max
        self.snippet_words = snippet_words

    async def run(self, args: GetServiceArgs, ctx: TurnContext) -> dict[str, Any]:
        info = await self.netops.get_service(service_id(args.service_id) or args.service_id)
        out = info.model_dump(include=set(SERVICE_FIELDS), mode="json")
        items = await self._incidents(info.cabinet_id, info.service_id, ctx)
        if items:
            out["related_incidents"] = [i.model_dump(exclude_none=True) for i in items]
            ctx.citations += [i.chunk_id for i in items if i.chunk_id not in ctx.citations]
            if ctx.emit is not None:
                await ctx.emit(CitationsMsg(turn_id=ctx.turn, items=[citation(i) for i in items]))
        return out

    async def _incidents(self, cabinet: str | None, sid: str, ctx: TurnContext) -> list[Any]:
        """Chats/tickets on the cabinet (decision 41); a failure only drops this extra."""
        if not (self.incidents and cabinet and self.incidents_max > 0):
            return []
        try:
            hits = await self.incidents.by_cabinet(cabinet)
        except Exception:  # noqa: BLE001 - the service lookup itself must still answer
            fields = {"session_id": ctx.session_id, "turn": ctx.turn, "hop": "tool"}
            log.warning("incident lookup failed", exc_info=True, extra={"fields": fields})
            return []
        picked = pick_incidents(hits, cabinet, self.incidents_max, sid)
        return [to_item(h, self.snippet_words) for h in picked]


class DiagnosticsHandler:
    name = "run_diagnostics"
    args_model = RunDiagnosticsArgs

    def __init__(self, netops: NetworkOpsAdapter) -> None:
        self.netops = netops

    async def run(self, args: RunDiagnosticsArgs, ctx: TurnContext) -> dict[str, Any]:
        sid = service_id(args.service_id) or args.service_id
        diag = await self.netops.diagnose(sid, args.scope)
        return diag.model_dump(mode="json", exclude_none=True)
