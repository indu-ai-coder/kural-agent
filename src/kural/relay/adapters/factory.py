"""Pick adapter implementations from config (SR_BACKEND / STOCK_BACKEND / NETOPS_BACKEND).

The relay asks the factory for an interface and never learns which backend it got.
"""

from __future__ import annotations

import httpx

from kural.relay.adapters.base import NetworkOpsAdapter, ServiceRequestAdapter, StockAdapter
from kural.relay.adapters.mock import (
    IdTokenProvider,
    MockNetworkOpsAdapter,
    MockServiceRequestAdapter,
    MockStockAdapter,
    OpsMockClient,
    is_local,
)
from kural.relay.adapters.sheets_client import SheetsClient
from kural.relay.adapters.sheets_service_requests import SheetsServiceRequestAdapter
from kural.shared.config import Settings


def ops_mock_client(settings: Settings, http: httpx.AsyncClient | None = None) -> OpsMockClient:
    """HTTP client for ops-mock: base URL + timeout from config, ID token unless localhost."""
    url = settings.ops_mock_url.rstrip("/")
    http = http or httpx.AsyncClient(base_url=url, timeout=settings.adapter_timeout_s)
    token = None if is_local(url) else IdTokenProvider(url)
    return OpsMockClient(http, token, write_timeout_s=settings.adapter_write_timeout_s)


def sheets_client(settings: Settings) -> SheetsClient:
    """Sheets client for SHEETS_SPREADSHEET_ID (ADC auth, adapter timeouts from config)."""
    return SheetsClient(
        settings.sheets_spreadsheet_id,
        timeout_s=settings.adapter_timeout_s,
        write_timeout_s=settings.adapter_write_timeout_s,
    )


def _not_built(kind: str, backend: str) -> NotImplementedError:
    return NotImplementedError(f"{kind}={backend} is not implemented yet")


def get_service_request_adapter(
    settings: Settings, http: httpx.AsyncClient | None = None
) -> ServiceRequestAdapter:
    """ServiceRequestAdapter for SR_BACKEND: ops-mock, or the Google Sheet (T19).

    The Sheets adapter checks service IDs through the NetworkOpsAdapter (the service directory).
    """
    if settings.sr_backend == "mock":
        return MockServiceRequestAdapter(ops_mock_client(settings, http))
    if settings.sr_backend == "sheets":
        netops = get_network_ops_adapter(settings, http)
        return SheetsServiceRequestAdapter(
            sheets_client(settings), settings.sheets_sr_range, netops.get_service
        )
    raise _not_built("SR_BACKEND", settings.sr_backend)


def get_stock_adapter(settings: Settings, http: httpx.AsyncClient | None = None) -> StockAdapter:
    """StockAdapter for STOCK_BACKEND (van stock stays on ops-mock in the 4-day plan)."""
    if settings.stock_backend == "mock":
        return MockStockAdapter(ops_mock_client(settings, http))
    raise _not_built("STOCK_BACKEND", settings.stock_backend)


def get_network_ops_adapter(
    settings: Settings, http: httpx.AsyncClient | None = None
) -> NetworkOpsAdapter:
    """NetworkOpsAdapter for NETOPS_BACKEND (mock only; a USP adapter can be added later)."""
    if settings.netops_backend == "mock":
        return MockNetworkOpsAdapter(ops_mock_client(settings, http))
    raise _not_built("NETOPS_BACKEND", settings.netops_backend)
