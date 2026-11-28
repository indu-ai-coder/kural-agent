"""Shared Firestore AsyncClient (honours FIRESTORE_EMULATOR_HOST and FIRESTORE_DATABASE)."""

from __future__ import annotations

from functools import lru_cache

from google.cloud.firestore import AsyncClient

from kural.shared.config import get_settings


@lru_cache
def get_db() -> AsyncClient:
    """Return the process-wide async Firestore client."""
    settings = get_settings()
    settings.export_emulator_env()
    return AsyncClient(project=settings.google_cloud_project, database=settings.firestore_database)
