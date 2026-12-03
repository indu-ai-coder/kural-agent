"""FirestorePendingStore on the emulator: atomic transitions, refusals, per-session queries."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta

from kural.relay.pending_store import FirestorePendingStore
from kural.shared.models import PendingAction

NOW = datetime(2026, 12, 3, 10, 0, tzinfo=UTC)


def action(cid: str, session: str = "s1", status: str = "pending") -> PendingAction:
    return PendingAction(
        confirmation_id=cid, session_id=session, uid_hash="a1b2c3d4e5f6",
        action_type="create_service_request", payload={"service_id": "SVC-88107"},
        readback_text="Raise a P1 SR. Confirm?", propose_turn=3, status=status,
        expires_at=NOW + timedelta(seconds=120), created_at=NOW,
    )  # fmt: skip


async def test_roundtrip_refusals_and_queries(ops_db) -> None:
    store = FirestorePendingStore(ops_db)
    await store.create(action("ca_AAAAAAAAAAAA"))
    await store.create(action("ca_BBBBBBBBBBBB", status="committed"))
    await store.create(action("ca_CCCCCCCCCCCC", session="s2"))
    got = await store.get("ca_AAAAAAAAAAAA")
    assert got is not None and got.expires_at == NOW + timedelta(seconds=120)
    assert await store.get("ca_ZZZZZZZZZZZZ") is None
    await store.add_refusal("ca_AAAAAAAAAAAA")
    await store.add_refusal("ca_AAAAAAAAAAAA")
    assert (await store.get("ca_AAAAAAAAAAAA")).refusals == 2
    assert [a.confirmation_id for a in await store.list_pending("s1")] == ["ca_AAAAAAAAAAAA"]
    assert await store.count_committed("s1") == 1 and await store.count_committed("s2") == 0


async def test_only_one_of_many_racing_transitions_wins(ops_db) -> None:
    store = FirestorePendingStore(ops_db)
    await store.create(action("ca_RRRRRRRRRRRR"))
    updates = [{"status": "committed", "external_id": f"SR-{i}"} for i in range(5)]
    results = await asyncio.gather(
        *(store.transition("ca_RRRRRRRRRRRR", "pending", u) for u in updates)
    )
    assert sorted(results) == [False, False, False, False, True]
    final = await store.get("ca_RRRRRRRRRRRR")
    assert final.status == "committed"
    assert not await store.transition("ca_RRRRRRRRRRRR", "pending", {"status": "cancelled"})
    assert not await store.transition("ca_NOPE00000000", "pending", {"status": "cancelled"})
