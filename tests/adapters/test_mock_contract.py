"""Contract suite against the mock adapters → ops-mock (in-process) → Firestore emulator."""

from __future__ import annotations

import pytest

from kural.relay.adapters.factory import (
    get_network_ops_adapter,
    get_service_request_adapter,
    get_stock_adapter,
)
from kural.shared.config import Settings
from tests.adapters.contract import (
    NetworkOpsAdapterContract,
    ServiceRequestAdapterContract,
    StockAdapterContract,
)

LOCAL = Settings(_env_file=None, ops_mock_url="http://localhost:8081")


@pytest.fixture
def sr_adapter(ops_client):
    return get_service_request_adapter(LOCAL, http=ops_client)


@pytest.fixture
def stock_adapter(ops_client):
    return get_stock_adapter(LOCAL, http=ops_client)


@pytest.fixture
def netops_adapter(ops_client):
    return get_network_ops_adapter(LOCAL, http=ops_client)


class TestMockServiceRequestAdapter(ServiceRequestAdapterContract):
    pass


class TestMockStockAdapter(StockAdapterContract):
    pass


class TestMockNetworkOpsAdapter(NetworkOpsAdapterContract):
    pass
