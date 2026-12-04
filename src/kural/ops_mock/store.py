"""Firestore access for ops-mock (collections in contracts/data-models.md §1).

Everything the API reads or writes goes through `OpsStore`, so routes stay free of Firestore
calls. IDs come from transaction counters in `mock_counters`; idempotent replays are stored in
`mock_idempotency` under a hash of (scope, key), because raw keys may contain any character.
"""

from __future__ import annotations

import asyncio
import hashlib
from datetime import UTC, datetime
from typing import Any

from google.api_core.exceptions import AlreadyExists
from google.cloud.firestore import AsyncClient, AsyncTransaction, FieldFilter, async_transactional

SERVICES = "services"
LINE_STATE = "mock_line_state"
VAN_STOCK = "mock_van_stock"
SERVICE_REQUESTS = "mock_service_requests"
REMOTE_ACTIONS = "mock_remote_actions"
IDEMPOTENCY = "mock_idempotency"
COUNTERS = "mock_counters"
COUNTER_START = {"service_requests": 20001, "remote_actions": 1}
STORE = "STORE-CHS"  # zone store location


@async_transactional
async def _take_next(transaction: AsyncTransaction, ref, start: int) -> int:  # noqa: ANN001
    snap = await ref.get(transaction=transaction)
    value = snap.get("next") if snap.exists else start
    transaction.set(ref, {"next": value + 1})
    return value


def idempotency_doc_id(scope: str, key: str) -> str:
    """Firestore-safe document ID for an idempotency key within a scope."""
    return hashlib.sha256(f"{scope}\n{key}".encode()).hexdigest()


class OpsStore:
    """Async Firestore store for the mock field-ops systems."""

    def __init__(self, db: AsyncClient) -> None:
        self.db = db

    async def get_service(self, service_id: str) -> dict[str, Any] | None:
        """Service document, or None."""
        snap = await self.db.collection(SERVICES).document(service_id).get()
        return snap.to_dict() if snap.exists else None

    async def cabinet_exists(self, cabinet_id: str) -> bool:
        """True if any service sits on this street cabinet."""
        query = self.db.collection(SERVICES).where(
            filter=FieldFilter("cabinet_id", "==", cabinet_id)
        )
        return bool(await query.limit(1).get())

    async def get_line_state(self, service_id: str) -> dict[str, Any] | None:
        """mock_line_state document, or None."""
        snap = await self.db.collection(LINE_STATE).document(service_id).get()
        return snap.to_dict() if snap.exists else None

    async def put_line_state(self, service_id: str, state: dict[str, Any]) -> None:
        """Replace the line state (stamps updated_at)."""
        doc = {**state, "service_id": service_id, "updated_at": datetime.now(UTC)}
        await self.db.collection(LINE_STATE).document(service_id).set(doc)

    async def next_id(self, counter: str) -> int:
        """Next value of a transaction counter (`service_requests` or `remote_actions`)."""
        ref = self.db.collection(COUNTERS).document(counter)
        return await _take_next(self.db.transaction(), ref, COUNTER_START[counter])

    def _replay_doc(self, scope: str, key: str):  # noqa: ANN202
        return self.db.collection(IDEMPOTENCY).document(idempotency_doc_id(scope, key))

    async def claim_replay(self, scope: str, key: str) -> bool:
        """Atomically reserve an idempotency key; False if another request holds or used it.

        Check-then-act lost a race: a client retry arriving while the first request was still
        running (6-8 s from a laptop) created a second record. `create()` fails if the
        document exists, so exactly one request per key does the work.
        """
        try:
            await self._replay_doc(scope, key).create(
                {"scope": scope, "status": "in_progress", "created_at": datetime.now(UTC)}
            )
        except AlreadyExists:
            return False
        return True

    async def release_replay(self, scope: str, key: str) -> None:
        """Drop a claim whose request failed, so a retry with the same key can run."""
        await self._replay_doc(scope, key).delete()

    async def get_replay(self, scope: str, key: str) -> dict[str, Any] | None:
        """Stored response for an idempotency key, or None (unknown or still in progress)."""
        snap = await self._replay_doc(scope, key).get()
        return (snap.to_dict() or {}).get("response_json") if snap.exists else None

    async def wait_replay(self, scope: str, key: str, wait_s: float) -> dict[str, Any] | None:
        """The response of the request holding the key, polled until it lands or `wait_s`."""
        deadline = asyncio.get_running_loop().time() + wait_s
        while True:
            if (found := await self.get_replay(scope, key)) is not None:
                return found
            if asyncio.get_running_loop().time() >= deadline:
                return None
            await asyncio.sleep(0.2)

    async def put_replay(self, scope: str, key: str, response: dict[str, Any]) -> None:
        """Remember the response sent for an idempotency key (completes the claim)."""
        await self._replay_doc(scope, key).set(
            {"scope": scope, "status": "done", "response_json": response,
             "created_at": datetime.now(UTC)}
        )  # fmt: skip

    async def save_service_request(self, sr: dict[str, Any], idempotency_key: str) -> None:
        """Store a new service request."""
        doc = {**sr, "idempotency_key": idempotency_key}
        await self.db.collection(SERVICE_REQUESTS).document(sr["sr_id"]).set(doc)

    async def get_service_request(self, sr_id: str) -> dict[str, Any] | None:
        """Service request without internal fields, or None."""
        snap = await self.db.collection(SERVICE_REQUESTS).document(sr_id).get()
        return _public(snap.to_dict()) if snap.exists else None

    async def list_service_requests(
        self, service_id: str | None, cabinet_id: str | None, status: str | None
    ) -> list[dict[str, Any]]:
        """Service requests matching every given filter, oldest first."""
        query = self.db.collection(SERVICE_REQUESTS)
        filters = (("service_id", service_id), ("cabinet_id", cabinet_id), ("status", status))
        for field, value in filters:
            if value is not None:
                query = query.where(filter=FieldFilter(field, "==", value))
        rows = [_public(s.to_dict()) for s in await query.get()]
        return sorted(rows, key=lambda r: r["sr_id"])

    async def count_open(self, service_id: str) -> int:
        """Open service requests for a service."""
        return len(await self.list_service_requests(service_id, None, "open"))

    async def save_remote_action(
        self, action: dict[str, Any], key: str, before: dict[str, Any], after: dict[str, Any]
    ) -> None:
        """Store a remote action with the line state before and after (for the demo UI)."""
        doc = {**action, "idempotency_key": key, "line_before": before, "line_after": after}
        await self.db.collection(REMOTE_ACTIONS).document(action["action_id"]).set(doc)

    async def list_remote_actions(self, service_id: str) -> list[dict[str, Any]]:
        """Remote actions for a service, newest first, including before/after line state."""
        query = self.db.collection(REMOTE_ACTIONS).where(
            filter=FieldFilter("service_id", "==", service_id)
        )
        rows = [s.to_dict() for s in await query.get()]
        return sorted(rows, key=lambda r: r["action_id"], reverse=True)

    async def all_stock(self) -> list[dict[str, Any]]:
        """Every van-stock row (the catalogue is small, ~40 rows)."""
        return [s.to_dict() for s in await self.db.collection(VAN_STOCK).get()]


def _public(doc: dict[str, Any]) -> dict[str, Any]:
    """Drop internal fields before a document is returned through the API."""
    return {k: v for k, v in doc.items() if k != "idempotency_key"}


def match_stock(
    rows: list[dict[str, Any]], q: str, service_type: str | None, limit: int = 5
) -> list[dict[str, Any]]:
    """Case-insensitive search on part_no / name / name_ta: every word of q must appear.

    Stocked rows come first, then vans before the zone store, so the engineer hears what is
    nearest; empty rows stay in the list because they carry the lead time.
    """
    words = q.casefold().split()
    hits = []
    for row in rows:
        if service_type and service_type not in row.get("compatible_service_types", []):
            continue
        haystack = " ".join(
            str(row.get(k) or "") for k in ("part_no", "name", "name_ta")
        ).casefold()
        if words and all(w in haystack for w in words):
            hits.append(row)
    hits.sort(key=lambda r: (r["qty"] == 0, r["location"] == STORE, r["part_no"], r["location"]))
    return hits[:limit]
