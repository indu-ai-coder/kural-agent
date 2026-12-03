"""Mock backends: ops-mock over HTTP (contracts/ops-mock.openapi.yaml).

Calls carry a Google ID token for the audience OPS_MOCK_URL (Cloud Run IAM), except on
localhost. Each call has a timeout (ADAPTER_TIMEOUT_S) and is retried once on 5xx or a
timeout/connection error; POSTs are safe to retry because they carry an Idempotency-Key.
HTTP errors map to AdapterError codes. Only this package imports httpx for these backends.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal
from urllib.parse import quote, urlparse

import httpx

from kural.relay.adapters.base import AdapterError, AdapterErrorCode
from kural.shared.models import (
    Diagnostics,
    DiagScope,
    RemoteAction,
    RemoteActionCreate,
    ServiceInfo,
    ServiceRequest,
    ServiceRequestCreate,
    ServiceRequestSummary,
    StockItem,
)

TokenProvider = Callable[[], Awaitable[str]]
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
TOKEN_TTL_S = 45 * 60  # Google ID tokens live 1 h; refresh well before


def is_local(url: str) -> bool:
    """True for localhost URLs, which need no ID token."""
    return (urlparse(url).hostname or "") in LOCAL_HOSTS


class IdTokenProvider:
    """Cached Google ID token for one audience (fetched off the event loop)."""

    def __init__(self, audience: str) -> None:
        self.audience = audience
        self._token: str | None = None
        self._expires = 0.0
        self._lock = asyncio.Lock()

    async def __call__(self) -> str:
        async with self._lock:
            if self._token is None or time.monotonic() >= self._expires:
                self._token = await asyncio.to_thread(self._fetch)
                self._expires = time.monotonic() + TOKEN_TTL_S
            return self._token

    def _fetch(self) -> str:
        from google.auth.transport.requests import Request
        from google.oauth2 import id_token

        return id_token.fetch_id_token(Request(), self.audience)


def _code_for(status: int) -> AdapterErrorCode:
    if status == 404:
        return "not_found"
    if status == 409:
        return "conflict"
    if status in (400, 422):
        return "validation"
    return "unavailable"


def _detail(resp: httpx.Response) -> str:
    try:
        detail = resp.json().get("detail")
    except ValueError:
        return resp.text[:200]
    if isinstance(detail, list):  # FastAPI request-validation errors
        return "; ".join(str(d.get("msg", d)) for d in detail)[:300]
    return str(detail)[:300]


class OpsMockClient:
    """Shared HTTP plumbing: auth header, timeout, one retry, error mapping."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        token: TokenProvider | None = None,
        write_timeout_s: float | None = None,
    ) -> None:
        self.http = http
        self.token = token
        self.write_timeout_s = write_timeout_s  # calls with an Idempotency-Key are writes

    async def call(
        self,
        method: Literal["GET", "POST"],
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> Any:
        """Send the request (retrying once on 5xx/timeout); return parsed JSON."""
        headers = {}
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        if self.token is not None:
            headers["Authorization"] = f"Bearer {await self.token()}"
        params = {k: v for k, v in (params or {}).items() if v is not None}
        resp: httpx.Response | None = None
        timeout = self.write_timeout_s if idempotency_key and self.write_timeout_s else None
        extra = {"timeout": timeout} if timeout else {}
        for attempt in (1, 2):
            try:
                resp = await self.http.request(
                    method, path, params=params, json=json, headers=headers, **extra
                )
            except httpx.TransportError as exc:  # timeouts and connection errors
                if attempt == 2:
                    raise AdapterError(
                        "unavailable", f"{method} {path}: {type(exc).__name__}", uncertain=True
                    ) from exc
                continue
            if resp.status_code < 500 or attempt == 2:
                break
        assert resp is not None
        if resp.is_success:
            return resp.json()
        raise AdapterError(
            _code_for(resp.status_code),
            f"{resp.status_code} {_detail(resp)}",
            uncertain=resp.status_code >= 500,
        )


def _seg(value: str) -> str:
    """URL path segment, fully escaped."""
    return quote(value, safe="")


class MockServiceRequestAdapter:
    """ServiceRequestAdapter backed by ops-mock /service-requests."""

    backend: Literal["mock"] = "mock"

    def __init__(self, client: OpsMockClient) -> None:
        self.client = client

    async def create(self, req: ServiceRequestCreate, idempotency_key: str) -> ServiceRequest:
        """Create an SR; the same idempotency key returns the same SR."""
        body = req.model_dump(mode="json")
        data = await self.client.call(
            "POST", "/service-requests", json=body, idempotency_key=idempotency_key
        )
        return ServiceRequest.model_validate(data)

    async def list_open(
        self, service_id: str | None = None, cabinet_id: str | None = None
    ) -> list[ServiceRequestSummary]:
        """Open SRs for a service and/or cabinet."""
        params = {"service_id": service_id, "cabinet_id": cabinet_id, "status": "open"}
        rows = await self.client.call("GET", "/service-requests", params=params)
        return [ServiceRequestSummary.model_validate(r) for r in rows]


class MockStockAdapter:
    """StockAdapter backed by ops-mock /van-stock."""

    backend: Literal["mock"] = "mock"

    def __init__(self, client: OpsMockClient) -> None:
        self.client = client

    async def lookup(self, part_query: str, service_type: str | None = None) -> list[StockItem]:
        """Up to 5 matching stock rows (empty rows included, with lead time)."""
        params = {"q": part_query, "service_type": service_type}
        rows = await self.client.call("GET", "/van-stock", params=params)
        return [StockItem.model_validate(r) for r in rows]


class MockNetworkOpsAdapter:
    """NetworkOpsAdapter backed by ops-mock /services."""

    backend: Literal["mock"] = "mock"

    def __init__(self, client: OpsMockClient) -> None:
        self.client = client

    async def get_service(self, service_id: str) -> ServiceInfo:
        """Service details with the number of open SRs."""
        data = await self.client.call("GET", f"/services/{_seg(service_id)}")
        return ServiceInfo.model_validate(data)

    async def diagnose(self, service_id: str, scope: DiagScope = "all") -> Diagnostics:
        """Read-only diagnostics."""
        path = f"/services/{_seg(service_id)}/diagnostics"
        return Diagnostics.model_validate(
            await self.client.call("GET", path, params={"scope": scope})
        )

    async def execute(
        self, service_id: str, req: RemoteActionCreate, idempotency_key: str
    ) -> RemoteAction:
        """Run a remote fix (write: guard only)."""
        path = f"/services/{_seg(service_id)}/actions"
        body = req.model_dump(mode="json")
        data = await self.client.call("POST", path, json=body, idempotency_key=idempotency_key)
        return RemoteAction.model_validate(data)
