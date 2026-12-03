"""`pending_actions` (contracts/data-models.md §1) for the ConfirmationGuard.

Status changes go through `transition(expected → new)`, which is atomic: a Firestore transaction
in the cloud, a lock in memory. Two confirms racing (voice + UI tap, or two relay instances) can
therefore never both move an action out of `pending`. `refused` is an outcome, never stored.
"""

from __future__ import annotations

import asyncio
import random
from typing import Any, Protocol

from google.api_core.exceptions import Aborted
from google.cloud.firestore import (
    AsyncClient,
    AsyncTransaction,
    FieldFilter,
    Increment,
    async_transactional,
)

from kural.shared.models import PendingAction

COLLECTION = "pending_actions"
TRANSITION_ROUNDS = 3  # rounds of transaction attempts before a contention error surfaces


class PendingStore(Protocol):
    async def create(self, action: PendingAction) -> None: ...
    async def get(self, confirmation_id: str) -> PendingAction | None: ...
    async def transition(
        self, confirmation_id: str, expected: str, updates: dict[str, Any]
    ) -> bool: ...  # noqa: E501
    async def add_refusal(self, confirmation_id: str) -> None: ...
    async def list_pending(self, session_id: str) -> list[PendingAction]: ...
    async def count_committed(self, session_id: str) -> int: ...


class MemoryPendingStore:
    """PendingStore in a dict (tests and local runs without Firestore)."""

    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def create(self, action: PendingAction) -> None:
        self.items[action.confirmation_id] = action.model_dump()

    async def get(self, confirmation_id: str) -> PendingAction | None:
        data = self.items.get(confirmation_id)
        return PendingAction.model_validate(data) if data else None

    async def transition(
        self, confirmation_id: str, expected: str, updates: dict[str, Any]
    ) -> bool:
        async with self._lock:
            data = self.items.get(confirmation_id)
            if data is None or data["status"] != expected:
                return False
            data.update(updates)
            return True

    async def add_refusal(self, confirmation_id: str) -> None:
        self.items[confirmation_id]["refusals"] += 1

    async def list_pending(self, session_id: str) -> list[PendingAction]:
        return [
            PendingAction.model_validate(d)
            for d in self.items.values()
            if d["session_id"] == session_id and d["status"] == "pending"
        ]

    async def count_committed(self, session_id: str) -> int:
        return sum(
            1
            for d in self.items.values()
            if d["session_id"] == session_id and d["status"] == "committed"
        )


@async_transactional
async def _transition(
    transaction: AsyncTransaction,
    ref,
    expected: str,
    updates: dict[str, Any],  # noqa: ANN001
) -> bool:
    snap = await ref.get(transaction=transaction)
    if not snap.exists or (snap.to_dict() or {}).get("status") != expected:
        return False
    transaction.update(ref, updates)
    return True


class FirestorePendingStore:
    """PendingStore on Firestore; equality-only queries, so no composite index is needed."""

    def __init__(self, db: AsyncClient) -> None:
        self.db = db

    def _ref(self, confirmation_id: str):  # noqa: ANN202
        return self.db.collection(COLLECTION).document(confirmation_id)

    async def create(self, action: PendingAction) -> None:
        await self._ref(action.confirmation_id).create(action.model_dump(mode="python"))

    async def get(self, confirmation_id: str) -> PendingAction | None:
        snap = await self._ref(confirmation_id).get()
        return PendingAction.model_validate(snap.to_dict()) if snap.exists else None

    async def transition(
        self, confirmation_id: str, expected: str, updates: dict[str, Any]
    ) -> bool:
        ref = self._ref(confirmation_id)
        for attempt in range(TRANSITION_ROUNDS):
            try:
                return await _transition(self.db.transaction(), ref, expected, updates)
            except (Aborted, ValueError):
                # Lost under contention (each round is up to 5 client attempts). If another
                # writer already moved it out of `expected`, that is simply "not mine".
                snap = await ref.get()
                if snap.exists and (snap.to_dict() or {}).get("status") != expected:
                    return False
                if attempt == TRANSITION_ROUNDS - 1:
                    raise
                await asyncio.sleep(random.uniform(0.05, 0.2) * (attempt + 1))
        return False  # unreachable: the loop returns or raises

    async def add_refusal(self, confirmation_id: str) -> None:
        await self._ref(confirmation_id).update({"refusals": Increment(1)})

    def _query(self, session_id: str, status: str):  # noqa: ANN202
        return (
            self.db.collection(COLLECTION)
            .where(filter=FieldFilter("session_id", "==", session_id))
            .where(filter=FieldFilter("status", "==", status))
        )

    async def list_pending(self, session_id: str) -> list[PendingAction]:
        snaps = await self._query(session_id, "pending").get()
        return [PendingAction.model_validate(s.to_dict()) for s in snaps]

    async def count_committed(self, session_id: str) -> int:
        return len(await self._query(session_id, "committed").select([]).get())
