"""Backend adapters behind stable interfaces (contracts/data-models.md §3)."""

from kural.relay.adapters.base import (
    AdapterError,
    NetworkOpsAdapter,
    ServiceRequestAdapter,
    StockAdapter,
)
from kural.relay.adapters.factory import (
    get_network_ops_adapter,
    get_service_request_adapter,
    get_stock_adapter,
)

__all__ = [
    "AdapterError",
    "NetworkOpsAdapter",
    "ServiceRequestAdapter",
    "StockAdapter",
    "get_network_ops_adapter",
    "get_service_request_adapter",
    "get_stock_adapter",
]
