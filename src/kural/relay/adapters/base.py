"""Adapter interfaces (contracts/data-models.md §3). The relay depends on these only.

Write methods (`ServiceRequestAdapter.create`, `NetworkOpsAdapter.execute`) are called **only**
from the ConfirmationGuard (CLAUDE.md §8 rule 1). Backends are picked by the factory from
SR_BACKEND / STOCK_BACKEND / NETOPS_BACKEND; a TR-369/USP network adapter can be added later as
NETOPS_BACKEND=usp behind the same NetworkOpsAdapter Protocol.
"""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

from kural.shared.models import (
    Diagnostics,
    DiagScope,
    RemoteActionCreate,
    RemoteActionResult,
    ServiceInfo,
    ServiceRequestCreate,
    ServiceRequestResult,
    ServiceRequestSummary,
    StockItem,
)

AdapterErrorCode = Literal["not_found", "conflict", "validation", "unavailable"]


class AdapterError(Exception):
    """Backend failure mapped to a small, backend-independent set of codes."""

    def __init__(self, code: AdapterErrorCode, message: str, uncertain: bool = False) -> None:
        super().__init__(f"{code}: {message}")
        self.code: AdapterErrorCode = code
        self.message = message
        # True when the backend may still have applied the request (a timeout, a dropped
        # connection, a 5xx): for a write the outcome is unknown, not failed (decision 45).
        self.uncertain = uncertain


@runtime_checkable
class ServiceRequestAdapter(Protocol):
    """Service requests (tickets) for back-office teams."""

    backend: Literal["mock", "sheets"]

    async def create(
        self, req: ServiceRequestCreate, idempotency_key: str
    ) -> ServiceRequestResult: ...

    async def list_open(
        self, service_id: str | None = None, cabinet_id: str | None = None
    ) -> list[ServiceRequestSummary]: ...


@runtime_checkable
class StockAdapter(Protocol):
    """Van and zone-store stock (read-only)."""

    backend: Literal["mock", "sheets"]

    async def lookup(self, part_query: str, service_type: str | None = None) -> list[StockItem]: ...


@runtime_checkable
class NetworkOpsAdapter(Protocol):
    """Customer services, diagnostics and remote fixes through the network operations API."""

    backend: Literal["mock"]

    async def get_service(self, service_id: str) -> ServiceInfo: ...

    async def diagnose(self, service_id: str, scope: DiagScope = "all") -> Diagnostics: ...

    async def execute(
        self, service_id: str, req: RemoteActionCreate, idempotency_key: str
    ) -> RemoteActionResult: ...
