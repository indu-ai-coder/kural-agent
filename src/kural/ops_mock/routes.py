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

    async def work() -> RemoteAction:
        return await _run_action(service_id, body, idempotency_key, store, rules)

    scope = f"actions:{service_id}"
    return RemoteAction.model_validate(await _once(store, scope, idempotency_key, response, work))


async def _run_action(
    service_id: str, body: RemoteActionCreate, idempotency_key: str, store: OpsStore,
    rules: DiagRules,
) -> RemoteAction:  # fmt: skip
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
    return action


async def _once(store: OpsStore, scope: str, key: str, response: Response, work) -> dict:  # noqa: ANN001
    """Run `work` once per Idempotency-Key, even when retries arrive while it is running.

    The first request claims the key and stores its response; a concurrent or later request
    with the same key waits for that response and gets it with 200. If the first one fails,
    the claim is released so a retry can run. Still running after IDEMPOTENCY_WAIT_S → 503
    (the caller treats it as "outcome unknown" and retries with the same key).
    """
    if not await store.claim_replay(scope, key):
        replay = await store.wait_replay(scope, key, get_settings().idempotency_wait_s)
        if replay is None:
            raise HTTPException(503, "a request with this Idempotency-Key is still in progress",
                                headers={"Retry-After": "2"})  # fmt: skip
        response.status_code = 200
        return replay
    try:
        result = await work()
    except BaseException:
        await store.release_replay(scope, key)
        raise
    body = result.model_dump(mode="json")
    await store.put_replay(scope, key, body)
    return body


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

    async def work() -> ServiceRequest:
        return await _create_sr(body, idempotency_key, store)

    return ServiceRequest.model_validate(
        await _once(store, "service-requests", idempotency_key, response, work)
    )


async def _create_sr(
    body: ServiceRequestCreate, idempotency_key: str, store: OpsStore
) -> ServiceRequest:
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
