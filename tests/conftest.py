"""Shared test fixtures."""

from __future__ import annotations

import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import httpx
import pytest

from kural.shared.config import Settings, get_settings
from tests.emulator import firestore_emulator


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--relay-url", default="ws://localhost:8080/ws",
        help="relay WebSocket for live end-to-end tests (local or Cloud Run)",
    )  # fmt: skip
    parser.addoption(
        "--relay-token", default=None,
        help="Firebase ID token for --relay-url (default: Auth emulator test user)",
    )  # fmt: skip


ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def repo_root() -> Path:
    return ROOT


@pytest.fixture
def clean_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    """Remove every Settings variable from the process env so defaults are visible."""
    for name in Settings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)
    get_settings.cache_clear()
    yield monkeypatch
    get_settings.cache_clear()


# ------------------------------------------------------------ Firestore emulator + ops-mock
@pytest.fixture(scope="session")
def emulator_host() -> Iterator[str]:
    """Running Firestore emulator (started once per session), or skip the test."""
    with firestore_emulator() as host:
        if host is None:
            pytest.skip("Firestore emulator unavailable (needs gcloud + Java 25 on PATH)")
        yield host


@pytest.fixture
async def ops_db(emulator_host: str, monkeypatch: pytest.MonkeyPatch):
    """Seeded Firestore client on a fresh emulator project (no clean-up needed)."""
    from google.cloud.firestore import AsyncClient

    from kural.ops_mock.seed import seed_firestore

    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", emulator_host)
    db = AsyncClient(project=f"demo-kural-{uuid.uuid4().hex[:10]}")
    await seed_firestore(db)
    yield db
    db.close()


@pytest.fixture
async def ops_client(ops_db, monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[httpx.AsyncClient]:
    """httpx client wired to the ops-mock app in-process, backed by `ops_db`."""
    from kural.ops_mock.main import app
    from kural.ops_mock.routes import get_store
    from kural.ops_mock.store import OpsStore

    monkeypatch.setenv("OPS_MOCK_PUBLIC_URL", "https://ops-mock.example")
    get_settings.cache_clear()
    app.dependency_overrides[get_store] = lambda: OpsStore(ops_db)
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://ops-mock") as client:
        yield client
    app.dependency_overrides.clear()
    get_settings.cache_clear()
