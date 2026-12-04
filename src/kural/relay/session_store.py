"""`sessions` documents (contracts/data-models.md §1): created at `ready`, closed on disconnect.

Resumption handles are stored here, never only in memory (Cloud Run affinity is best-effort).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Protocol

from kural.shared.models import SessionDoc

COLLECTION = "sessions"


class SessionStore(Protocol):
    async def create(self, doc: SessionDoc) -> None: ...
    async def set_handle(self, session_id: str, handle: str) -> None: ...
    async def close(
        self, session_id: str, turns: int, lang_counts: dict[str, int],
        stats: dict[str, Any] | None = None,
    ) -> None: ...  # fmt: skip


class FirestoreSessionStore:
    """SessionStore on Firestore."""

    def __init__(self, db) -> None:  # noqa: ANN001 (AsyncClient)
        self.db = db

    def _ref(self, session_id: str):  # noqa: ANN202
        return self.db.collection(COLLECTION).document(session_id)

    async def create(self, doc: SessionDoc) -> None:
        await self._ref(doc.session_id).set(doc.model_dump())

    async def set_handle(self, session_id: str, handle: str) -> None:
        await self._ref(session_id).set({"resume_handle": handle}, merge=True)

    async def close(
        self, session_id: str, turns: int, lang_counts: dict[str, int],
        stats: dict[str, Any] | None = None,
    ) -> None:  # fmt: skip
        update: dict[str, Any] = {
            "ended_at": datetime.now(UTC),
            "turns": turns,
            "lang_counts": lang_counts,
        } | (stats or {})  # T13: read-back fidelity + resolved/escalated
        await self._ref(session_id).set(update, merge=True)


class MemorySessionStore:
    """In-memory SessionStore for tests and offline runs."""

    def __init__(self) -> None:
        self.docs: dict[str, dict[str, Any]] = {}

    async def create(self, doc: SessionDoc) -> None:
        self.docs[doc.session_id] = doc.model_dump()

    async def set_handle(self, session_id: str, handle: str) -> None:
        self.docs[session_id]["resume_handle"] = handle

    async def close(
        self, session_id: str, turns: int, lang_counts: dict[str, int],
        stats: dict[str, Any] | None = None,
    ) -> None:  # fmt: skip
        self.docs[session_id].update(
            ended_at=datetime.now(UTC), turns=turns, lang_counts=lang_counts, **(stats or {})
        )
