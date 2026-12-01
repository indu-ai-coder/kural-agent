"""ops-mock REST API: exactly the paths in contracts/ops-mock.openapi.yaml (v2.1)."""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response

from kural.ops_mock.diagnostics import DiagRules, apply_action, diagnose, load_rules
from kural.ops_mock.store import OpsStore, match_stock
from kural.shared.config import get_settings
from kural.shared.domain import remote_action_error
from kural.shared.firestore import get_db
from kural.shared.models import (
    Diagnostics,
    DiagScope,
    RemoteAction,
    RemoteActionCreate,
    Service,
    ServiceRequest,
    ServiceRequestCreate,
    SrStatus,
    StockItem,
)

router = APIRouter()
IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=1)]


def get_store() -> OpsStore:
    """Firestore-backed store (overridden in tests)."""
    return OpsStore(get_db())


@lru_cache
def get_rules() -> DiagRules:
    """Diagnostic thresholds from data/seed/diag_rules.json."""
    return load_rules()


Store = Annotated[OpsStore, Depends(get_store)]
Rules = Annotated[DiagRules, Depends(get_rules)]


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}


async def _service_or_404(store: OpsStore, service_id: str) -> dict:
    svc = await store.get_service(service_id)
    if svc is None:
        raise HTTPException(404, f"unknown service {service_id}")
    return svc


@router.get("/services/{service_id}", responses={404: {"description": "not found"}})
async def get_service(service_id: str, store: Store) -> Service:
    """Service with its number of open service requests."""
    svc = await _service_or_404(store, service_id)
    return Service(**svc, open_requests=await store.count_open(service_id))


@router.get("/services/{service_id}/diagnostics", responses={404: {"description": "unknown"}})
async def get_diagnostics(
    service_id: str, store: Store, rules: Rules, scope: DiagScope = "all"
) -> Diagnostics:
    """Read-only diagnostics from mock_line_state, flagged with diag_rules.json."""
    svc = await _service_or_404(store, service_id)
    state = await store.get_line_state(service_id) or {}
    now = datetime.now(UTC)
    return diagnose(service_id, svc["service_type"], state, scope, rules, now)


@router.post(
    "/services/{service_id}/actions",
    status_code=201,
    responses={200: {"description": "idempotent replay"}, 404: {}, 422: {}},
)
async def run_action(
    service_id: str,
    body: RemoteActionCreate,
    idempotency_key: IdempotencyKey,
    response: Response,
    store: Store,
    rules: Rules,
) -> RemoteAction:
    """Run a remote fix; mutates mock_line_state so a following diagnostics call shows it."""
    scope = f"actions:{service_id}"
    if (replay := await store.get_replay(scope, idempotency_key)) is not None:
        response.status_code = 200
        return RemoteAction.model_validate(replay)
    svc = await _service_or_404(store, service_id)
    if error := remote_action_error(svc["service_type"], body.action, body.params):
        raise HTTPException(422, error)
    before = await store.get_line_state(service_id) or {}
    after, detail = apply_action(before, body.action, body.params, rules)
    action = RemoteAction(
        **body.model_dump(),
        action_id=f"RA-{await store.next_id('remote_actions'):04d}",
        service_id=service_id,
        status="done",
        detail=detail,
        created_at=datetime.now(UTC),
    )
    await store.put_line_state(service_id, after)
    await store.save_remote_action(action.model_dump(), idempotency_key, before, after)
    await store.put_replay(scope, idempotency_key, action.model_dump(mode="json"))
    return action


@router.get("/van-stock")
async def van_stock(
    store: Store, q: str, service_type: Literal["ftth", "dth"] | None = None
) -> list[StockItem]:
    """Parts by number/name (EN or TA) across vans and the zone store (max 5)."""
    return [StockItem(**row) for row in match_stock(await store.all_stock(), q, service_type)]


@router.get("/service-requests")
async def list_service_requests(
    store: Store,
    service_id: str | None = None,
    cabinet_id: str | None = None,
    status: Annotated[SrStatus | None, Query()] = None,
) -> list[ServiceRequest]:
    """Service requests filtered by service, cabinet and status."""
    rows = await store.list_service_requests(service_id, cabinet_id, status)
    return [ServiceRequest.model_validate(r) for r in rows]


@router.post(
    "/service-requests",
    status_code=201,
    responses={200: {"description": "idempotent replay"}, 422: {}},
)
async def create_service_request(
    body: ServiceRequestCreate, idempotency_key: IdempotencyKey, response: Response, store: Store
) -> ServiceRequest:
    """Create an SR (SR-20001…); the same Idempotency-Key returns the first SR with 200."""
    if (replay := await store.get_replay("service-requests", idempotency_key)) is not None:
        response.status_code = 200
        return ServiceRequest.model_validate(replay)
    cabinet_id = await _validate_target(store, body)
    sr_id = f"SR-{await store.next_id('service_requests')}"
    base = get_settings().ops_mock_public_url.rstrip("/")
    sr = ServiceRequest(
        **body.model_dump(exclude={"cabinet_id"}),
        cabinet_id=cabinet_id,
        sr_id=sr_id,
        status="open",
        created_at=datetime.now(UTC),
        url=f"{base}/ui/service-requests/{sr_id}",
    )
    await store.save_service_request(sr.model_dump(), idempotency_key)
    await store.put_replay("service-requests", idempotency_key, sr.model_dump(mode="json"))
    return sr


async def _validate_target(store: OpsStore, body: ServiceRequestCreate) -> str | None:
    """Check service/cabinet; returns the cabinet to store (the service's, if not given)."""
    cabinet_id = body.cabinet_id
    if body.service_id:
        svc = await store.get_service(body.service_id)
        if svc is None:
            raise HTTPException(422, f"unknown service {body.service_id}")
        if cabinet_id and svc["cabinet_id"] and cabinet_id != svc["cabinet_id"]:
            where = f"{body.service_id} is on {svc['cabinet_id']}, not {cabinet_id}"
            raise HTTPException(422, where)
        cabinet_id = cabinet_id or svc["cabinet_id"]
    elif cabinet_id and not await store.cabinet_exists(cabinet_id):
        raise HTTPException(422, f"unknown cabinet {cabinet_id}")
    return cabinet_id


@router.get("/service-requests/{sr_id}", responses={404: {"description": "not found"}})
async def get_service_request(sr_id: str, store: Store) -> ServiceRequest:
    """One service request."""
    sr = await store.get_service_request(sr_id)
    if sr is None:
        raise HTTPException(404, f"unknown service request {sr_id}")
    return ServiceRequest.model_validate(sr)
