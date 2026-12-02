"""check_van_stock and get_open_requests → StockAdapter / ServiceRequestAdapter (reads)."""

from __future__ import annotations

from typing import Any

from kural.relay.adapters.base import (
    AdapterError,
    NetworkOpsAdapter,
    ServiceRequestAdapter,
    StockAdapter,
)
from kural.relay.tool_handlers.ids import cabinet_id, service_id
from kural.relay.tools import TurnContext
from kural.shared.models import CheckVanStockArgs, GetOpenRequestsArgs

STOCK_FIELDS = ("part_no", "name", "qty", "location", "lead_time_days")


class StockHandler:
    name = "check_van_stock"
    args_model = CheckVanStockArgs

    def __init__(self, stock: StockAdapter, netops: NetworkOpsAdapter) -> None:
        self.stock = stock
        self.netops = netops

    async def run(self, args: CheckVanStockArgs, ctx: TurnContext) -> dict[str, Any]:
        service_type = None
        if sid := service_id(args.service_id):
            try:  # the service only narrows the search; an unknown ID must not fail it
                service_type = (await self.netops.get_service(sid)).service_type
            except AdapterError:
                service_type = None
        items = await self.stock.lookup(args.part_query, service_type)
        return {"items": [i.model_dump(include=set(STOCK_FIELDS)) for i in items]}


class OpenRequestsHandler:
    name = "get_open_requests"
    args_model = GetOpenRequestsArgs

    def __init__(self, requests: ServiceRequestAdapter) -> None:
        self.requests = requests

    async def run(self, args: GetOpenRequestsArgs, ctx: TurnContext) -> dict[str, Any]:
        items = await self.requests.list_open(
            service_id(args.service_id), cabinet_id(args.cabinet_id)
        )
        return {"items": [i.model_dump(exclude_none=True) for i in items]}
