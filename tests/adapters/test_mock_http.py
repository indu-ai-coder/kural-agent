"""Mock adapter HTTP behaviour without a backend: retries, error mapping, auth, factory."""

from __future__ import annotations

import httpx
import pytest

from kural.relay.adapters.base import AdapterError
from kural.relay.adapters.factory import (
    get_network_ops_adapter,
    get_service_request_adapter,
    get_stock_adapter,
    ops_mock_client,
)
from kural.relay.adapters.mock import IdTokenProvider, MockStockAdapter, OpsMockClient, is_local
from kural.shared.config import Settings

STOCK_ROW = {
    "part_no": "PATCH-SCAPC-3M",
    "name": "SC/APC patch cord 3 m",
    "qty": 6,
    "location": "VAN-07",
}  # noqa: E501


def client_with(handler, token=None) -> OpsMockClient:
    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://ops")
    return OpsMockClient(http, token)


async def test_retries_once_on_5xx_then_succeeds():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(503) if len(calls) == 1 else httpx.Response(200, json=[STOCK_ROW])

    items = await MockStockAdapter(client_with(handler)).lookup("patch cord")
    assert len(calls) == 2 and items[0].part_no == "PATCH-SCAPC-3M"


async def test_second_5xx_is_unavailable():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(500, json={"detail": "boom"})

    with pytest.raises(AdapterError) as err:
        await MockStockAdapter(client_with(handler)).lookup("x")
    assert err.value.code == "unavailable" and len(calls) == 2
    assert err.value.uncertain  # a 5xx may have been applied


async def test_timeout_is_retried_then_unavailable():
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(AdapterError) as err:
        await MockStockAdapter(client_with(handler)).lookup("x")
    assert err.value.code == "unavailable" and "ReadTimeout" in err.value.message
    assert len(calls) == 2 and err.value.uncertain  # the backend may still have done it


async def test_writes_use_the_write_timeout_and_reads_the_default():
    seen = []

    def handler(request):
        seen.append((request.method, request.extensions["timeout"]["read"]))
        return httpx.Response(200, json=[] if request.method == "GET" else {"ok": True})

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler), base_url="http://ops",
                             timeout=3.0)  # fmt: skip
    client = OpsMockClient(http, None, write_timeout_s=5.0)
    await client.call("GET", "/van-stock")
    await client.call("POST", "/service-requests", json={}, idempotency_key="ca_AAAAAAAAAAAA")
    assert seen == [("GET", 3.0), ("POST", 5.0)]


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (404, "not_found"),
        (409, "conflict"),
        (422, "validation"),
        (400, "validation"),
        (401, "unavailable"),
    ],  # noqa: E501
)
async def test_4xx_maps_to_codes_without_retry(status, code):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, json={"detail": [{"msg": "bad channel"}]})

    with pytest.raises(AdapterError) as err:
        await MockStockAdapter(client_with(handler)).lookup("x")
    assert err.value.code == code and len(calls) == 1 and not err.value.uncertain
    if status == 422:
        assert "bad channel" in err.value.message


async def test_token_header_and_none_params_dropped():
    seen = {}

    async def token() -> str:
        return "tok-123"

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        seen["query"] = dict(request.url.params)
        return httpx.Response(200, json=[])

    await MockStockAdapter(client_with(handler, token)).lookup("patch")
    assert seen == {"auth": "Bearer tok-123", "query": {"q": "patch"}}


async def test_post_sends_idempotency_key_and_escapes_path():
    seen = {}

    def handler(request):
        seen["path"] = request.url.raw_path.decode()
        seen["key"] = request.headers.get("idempotency-key")
        return httpx.Response(404, json={"detail": "unknown service"})

    from kural.relay.adapters.mock import MockNetworkOpsAdapter
    from kural.shared.models import RemoteActionCreate

    adapter = MockNetworkOpsAdapter(client_with(handler))
    req = RemoteActionCreate(action="reboot_ont", reason_en="x", created_by="user-1")
    with pytest.raises(AdapterError):
        await adapter.execute("SVC/../1", req, "ca_abc")
    assert seen == {"path": "/services/SVC%2F..%2F1/actions", "key": "ca_abc"}


async def test_id_token_provider_caches(monkeypatch):
    fetched = []
    provider = IdTokenProvider("https://ops-mock.run.app")
    monkeypatch.setattr(provider, "_fetch", lambda: fetched.append(1) or f"t{len(fetched)}")
    assert await provider() == "t1"
    assert await provider() == "t1"
    assert len(fetched) == 1


def test_is_local():
    assert is_local("http://localhost:8081") and is_local("http://127.0.0.1:9")
    assert not is_local("https://ops-mock-abc-uc.a.run.app")


def test_factory_uses_config():
    local = Settings(_env_file=None, ops_mock_url="http://localhost:8081", adapter_timeout_s=2.5)
    client = ops_mock_client(local)
    assert client.token is None
    assert str(client.http.base_url) == "http://localhost:8081"
    assert client.http.timeout.read == 2.5
    cloud = Settings(_env_file=None, ops_mock_url="https://ops-mock-abc-uc.a.run.app")
    token = ops_mock_client(cloud).token
    assert isinstance(token, IdTokenProvider) and token.audience == cloud.ops_mock_url
    assert get_service_request_adapter(local).backend == "mock"
    assert get_stock_adapter(local).backend == "mock"
    assert get_network_ops_adapter(local).backend == "mock"


def test_factory_rejects_backends_not_built_yet():
    """SR_BACKEND=sheets exists since T19 (it needs a spreadsheet ID); STOCK_BACKEND=sheets not."""
    sheets = Settings(_env_file=None, sr_backend="sheets", stock_backend="sheets")
    with pytest.raises(ValueError, match="SHEETS_SPREADSHEET_ID"):
        get_service_request_adapter(sheets)
    with pytest.raises(NotImplementedError, match="STOCK_BACKEND=sheets"):
        get_stock_adapter(sheets)


def test_no_httpx_for_backends_outside_adapters():
    """CLAUDE.md / T09: only kural.relay.adapters may import httpx for these backends."""
    import re
    from pathlib import Path

    relay = Path(__file__).resolve().parents[2] / "src/kural/relay"
    offenders = [
        p.relative_to(relay).as_posix()
        for p in relay.rglob("*.py")
        if "adapters" not in p.parts
        and re.search(r"^\s*(import httpx|from httpx)", p.read_text(encoding="utf-8"), re.M)
    ]
    assert offenders == []
