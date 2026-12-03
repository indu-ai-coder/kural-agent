"""Recent incidents on a service's street cabinet, attached to `get_service` (decisions 41, 42).

A late service ID often arrives after the knowledge search already ran without it, and the
Live model rarely searches again (V01: 1 of 6 runs). So when `get_service` returns a cabinet,
the relay adds chats and tickets tagged with exactly that cabinet: a Firestore tag lookup, no
embedding and no LLM. Guardrails (decision 42): exact cabinet tag; none for DTH (no cabinet);
dated chats/tickets only, newest first, dropped when older than `max_age_days` before the
newest chat/ticket in the corpus; framed as context, never as the cause; the model decides.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Protocol

from google.cloud.firestore import FieldFilter

from kural.relay.retriever import CHUNK_FIELDS, Hit

INCIDENT_TYPES = ("chat", "ticket")


@dataclass(frozen=True)
class IncidentMap:
    """Chat/ticket chunks by cabinet tag, and the newest chat/ticket date in the corpus."""

    by_cabinet: dict[str, list[Hit]] = field(default_factory=dict)
    newest: date | None = None


class IncidentIndex(Protocol):
    async def snapshot(self) -> IncidentMap: ...


def hit_date(hit: Hit) -> date | None:
    """The chunk's `doc_date` (ISO), or None when missing or malformed."""
    try:
        return date.fromisoformat(hit.data.get("doc_date") or "")
    except ValueError:
        return None


def _doc_id(hit: Hit) -> str:
    return hit.data.get("doc_id") or hit.chunk_id.split("#")[0]


def pick_incidents(
    hits: list[Hit], cabinet_id: str, limit: int, newest: date | None, max_age_days: int
) -> list[Hit]:
    """Dated chats/tickets tagged exactly `cabinet_id`, newest first, within the age window.

    One chunk per doc: the first (by chunk ID) whose text names the cabinet, else its first.
    Same date: chats before tickets.
    """
    if newest is None or limit <= 0:
        return []
    oldest = newest - timedelta(days=max_age_days)
    per_doc: dict[str, list[Hit]] = {}
    for h in hits:
        when = hit_date(h)
        if (
            h.data.get("source_type") in INCIDENT_TYPES
            and cabinet_id in (h.data.get("cabinet_ids") or [])
            and when is not None
            and when >= oldest
        ):
            per_doc.setdefault(_doc_id(h), []).append(h)
    chosen = []
    for chunks in per_doc.values():
        chunks.sort(key=lambda h: h.chunk_id)
        naming = [h for h in chunks if cabinet_id in h.data.get("text", "")]
        chosen.append((naming or chunks)[0])
    chosen.sort(key=_doc_id)
    chosen.sort(key=lambda h: INCIDENT_TYPES.index(h.data["source_type"]))
    chosen.sort(key=hit_date, reverse=True)  # stable: newest first, then chats, then doc ID
    return chosen[:limit]


def build_map(hits: list[Hit]) -> IncidentMap:
    """Index chat/ticket chunks by each cabinet tag; newest = latest dated chat/ticket."""
    by_cabinet: dict[str, list[Hit]] = {}
    dates = [d for h in hits if (d := hit_date(h)) is not None]
    for h in hits:
        for cabinet in h.data.get("cabinet_ids") or []:
            by_cabinet.setdefault(cabinet, []).append(h)
    return IncidentMap(by_cabinet, max(dates) if dates else None)


class FirestoreIncidentIndex:
    """All chat/ticket chunks, loaded once into an IncidentMap.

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
        self._task: asyncio.Task[IncidentMap] | None = None
        self._loaded_at = 0.0

    def warm(self) -> None:
        """Start the load now if an event loop is running (first WebSocket), else do nothing."""
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            return
        self._load()

    async def snapshot(self) -> IncidentMap:
        return await asyncio.wait_for(asyncio.shield(self._load()), self.timeout_s)

    def _load(self) -> asyncio.Task[IncidentMap]:
        stale = time.monotonic() - self._loaded_at > self.ttl_s
        failed = self._task is not None and self._task.done() and self._task.exception()
        if self._task is None or failed or (stale and self._task.done()):
            self._loaded_at = time.monotonic()
            self._task = asyncio.create_task(self._load_all())
        return self._task

    async def _load_all(self) -> IncidentMap:
        query = (
            self.db.collection(self.collection)
            .where(filter=FieldFilter("source_type", "in", list(INCIDENT_TYPES)))
            .select(list(CHUNK_FIELDS))
        )
        return build_map([Hit(s.id, 1.0, s.to_dict() or {}) for s in await query.get()])
