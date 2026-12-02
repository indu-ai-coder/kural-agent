"""get_service and run_diagnostics → NetworkOpsAdapter (reads only; execute is guard-only)."""

from __future__ import annotations

from typing import Any

from kural.relay.adapters.base import NetworkOpsAdapter
from kural.relay.tool_handlers.ids import service_id
from kural.relay.tools import TurnContext
from kural.shared.models import GetServiceArgs, RunDiagnosticsArgs

SERVICE_FIELDS = (
    "service_id", "service_type", "plan", "area", "cabinet_id", "devices", "open_requests",
)  # fmt: skip


class ServiceHandler:
    name = "get_service"
    args_model = GetServiceArgs

    def __init__(self, netops: NetworkOpsAdapter) -> None:
        self.netops = netops

    async def run(self, args: GetServiceArgs, ctx: TurnContext) -> dict[str, Any]:
        info = await self.netops.get_service(service_id(args.service_id) or args.service_id)
        return info.model_dump(include=set(SERVICE_FIELDS), mode="json")


class DiagnosticsHandler:
    name = "run_diagnostics"
    args_model = RunDiagnosticsArgs

    def __init__(self, netops: NetworkOpsAdapter) -> None:
        self.netops = netops

    async def run(self, args: RunDiagnosticsArgs, ctx: TurnContext) -> dict[str, Any]:
        sid = service_id(args.service_id) or args.service_id
        diag = await self.netops.diagnose(sid, args.scope)
        return diag.model_dump(mode="json", exclude_none=True)
