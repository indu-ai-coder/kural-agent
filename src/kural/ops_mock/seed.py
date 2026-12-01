"""Load data/seed/*.json into Firestore (used by scripts/seed.py and the tests).

services → `services`, line_state → `mock_line_state`, van_stock → `mock_van_stock`
(doc id `{location}:{part_no}`). `reset=True` also clears the runtime collections (SRs, remote
actions, idempotency keys, counters) so a demo can start from SR-20001 / RA-0001 again.
diag_rules.json is not loaded: ops-mock reads it from the file.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from google.cloud.firestore import AsyncClient

from kural.ops_mock import store

SEED_DIR = Path(__file__).resolve().parents[3] / "data" / "seed"
RUNTIME = (store.SERVICE_REQUESTS, store.REMOTE_ACTIONS, store.IDEMPOTENCY, store.COUNTERS)
BATCH = 400  # Firestore allows 500 writes per batch


def load_seed(seed_dir: Path = SEED_DIR) -> dict[str, list[dict[str, Any]]]:
    """The three seed collections from JSON, keyed by Firestore collection name."""

    def read(name: str) -> list[dict[str, Any]]:
        return json.loads((seed_dir / f"{name}.json").read_text(encoding="utf-8"))

    return {
        store.SERVICES: read("services"),
        store.LINE_STATE: read("line_state"),
        store.VAN_STOCK: read("van_stock"),
    }


def doc_id(collection: str, row: dict[str, Any]) -> str:
    """Document ID for a seed row (contracts/data-models.md §1)."""
    if collection == store.VAN_STOCK:
        return f"{row['location']}:{row['part_no']}"
    return row["service_id"]


async def _clear(db: AsyncClient, collection: str) -> int:
    count = 0
    async for snap in db.collection(collection).stream():
        await snap.reference.delete()
        count += 1
    return count


async def seed_firestore(
    db: AsyncClient, seed_dir: Path = SEED_DIR, reset: bool = False
) -> dict[str, int]:
    """Upsert the seed (overwrites line state, so earlier fixes are undone); returns counts."""
    counts: dict[str, int] = {}
    if reset:
        for collection in RUNTIME:
            counts[f"cleared:{collection}"] = await _clear(db, collection)
    for collection, rows in load_seed(seed_dir).items():
        for start in range(0, len(rows), BATCH):
            batch = db.batch()
            for row in rows[start : start + BATCH]:
                batch.set(db.collection(collection).document(doc_id(collection, row)), row)
            await batch.commit()
        counts[collection] = len(rows)
    return counts
