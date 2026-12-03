"""Related incidents on a service's street cabinet, attached to `get_service` (decision 41).

A late service ID often arrives after the knowledge search already ran without it, and the
Live model rarely searches again (V01: 1 of 6 runs). So when `get_service` returns a cabinet,
the relay looks up chats and tickets tagged with that cabinet: an exact Firestore query on the
chunks' `cabinet_ids` tags, no embedding and no LLM, so the result is deterministic.
"""

from __future__ import annotations

import asyncio
import time
from typing import Protocol

from google.cloud.firestore import FieldFilter

from kural.relay.retriever import CHUNK_FIELDS, Hit

INCIDENT_TYPES = ("chat", "ticket")  # chats first: they carry what is happening now


class IncidentIndex(Protocol):
    async def by_cabinet(self, cabinet_id: str) -> list[Hit]: ...


def _doc_id(hit: Hit) -> str:
    return hit.data.get("doc_id") or hit.chunk_id.split("#")[0]


def pick_incidents(
    hits: list[Hit], cabinet_id: str, limit: int, service_id: str | None = None
) -> list[Hit]:
    """Chats, then tickets, on `cabinet_id`; one chunk per doc.

    Within a type, docs naming `service_id` come first (that service's own history), then the
    newest doc ID. Per doc, the first chunk (by chunk ID) whose text names the cabinet, else its
    first chunk.
    """
    per_doc: dict[str, list[Hit]] = {}
    for h in hits:
        if h.data.get("source_type") in INCIDENT_TYPES and cabinet_id in (
            h.data.get("cabinet_ids") or []
        ):
            per_doc.setdefault(_doc_id(h), []).append(h)
    chosen = []
    for chunks in per_doc.values():
        chunks.sort(key=lambda h: h.chunk_id)
        naming = [h for h in chunks if cabinet_id in h.data.get("text", "")]
        chosen.append((naming or chunks)[0])
    names_service = {
        _doc_id(h) for h in hits if service_id and service_id in h.data.get("text", "")
    }
    chosen.sort(key=_doc_id, reverse=True)  # newer IDs (dates, ticket numbers) first
    chosen.sort(
        key=lambda h: (INCIDENT_TYPES.index(h.data["source_type"]), _doc_id(h) not in names_service)
    )  # stable sort keeps newest-first within each group
    return chosen[:limit]


class FirestoreIncidentIndex:
    """All chat/ticket chunks with a cabinet tag, loaded once into a cabinet → chunks map.

    One shared load task, refreshed after `ttl_s` (the KB only changes on ingest). A caller
    waits at most `timeout_s`; on timeout the load keeps running, so the next call is instant.
    """

    def __init__(
        self,
        db,
        collection: str = "kb_chunks",
        timeout_s: float = 1.5,
        ttl_s: float = 600.0,  # noqa: ANN001
    ) -> None:
        self.db = db
        self.collection = collection
        self.timeout_s = timeout_s
        self.ttl_s = ttl_s
        self._task: asyncio.Task[dict[str, list[Hit]]] | None = None
        self._loaded_at = 0.0

    def warm(self) -> None:
        """Start the load now if an event loop is running (first WebSocket), else do nothing."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        self._load()

    async def by_cabinet(self, cabinet_id: str) -> list[Hit]:
        index = await asyncio.wait_for(asyncio.shield(self._load()), self.timeout_s)
        return index.get(cabinet_id, [])

    def _load(self) -> asyncio.Task[dict[str, list[Hit]]]:
        stale = time.monotonic() - self._loaded_at > self.ttl_s
        failed = self._task is not None and self._task.done() and self._task.exception()
        if self._task is None or failed or (stale and self._task.done()):
            self._loaded_at = time.monotonic()
            self._task = asyncio.create_task(self._load_all())
        return self._task

    async def _load_all(self) -> dict[str, list[Hit]]:
        query = (
            self.db.collection(self.collection)
            .where(filter=FieldFilter("source_type", "in", list(INCIDENT_TYPES)))
            .select(list(CHUNK_FIELDS))
        )
        index: dict[str, list[Hit]] = {}
        for snap in await query.get():
            data = snap.to_dict() or {}
            for cabinet in data.get("cabinet_ids") or []:
                index.setdefault(cabinet, []).append(Hit(snap.id, 1.0, data))
        return index
