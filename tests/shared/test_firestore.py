"""get_db(): uses Settings for project, database and the emulator host."""

from __future__ import annotations

import os

import pytest

from kural.shared import firestore


def test_get_db_uses_settings(clean_env: pytest.MonkeyPatch) -> None:
    calls: list[dict] = []

    class FakeClient:
        def __init__(self, **kwargs: object) -> None:
            calls.append(kwargs)

    clean_env.setattr(firestore, "AsyncClient", FakeClient)
    clean_env.setenv("GOOGLE_CLOUD_PROJECT", "demo-proj")
    clean_env.setenv("FIRESTORE_DATABASE", "kural-db")
    clean_env.setenv("FIRESTORE_EMULATOR_HOST", "localhost:8085")
    firestore.get_db.cache_clear()
    try:
        firestore.get_db()
        assert firestore.get_db() is firestore.get_db()
    finally:
        firestore.get_db.cache_clear()
    assert calls == [{"project": "demo-proj", "database": "kural-db"}]
    assert os.environ["FIRESTORE_EMULATOR_HOST"] == "localhost:8085"
