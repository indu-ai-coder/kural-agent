"""Relay service (T10): `GET /healthz` and `WS /ws`, one Gemini Live session per client.

uv run uvicorn kural.relay.main:app --reload --port 8080
"""

from __future__ import annotations

from functools import lru_cache

from fastapi import FastAPI, WebSocket

from kural.relay.ws_handler import RelayDeps, handle_ws

app = FastAPI(title="Kural relay", version="0.1.0")


@lru_cache
def get_deps() -> RelayDeps:
    """Real services, built once per process (tests override this)."""
    from google import genai

    from kural.relay.auth import FirebaseVerifier
    from kural.relay.live_session import live_config_builder
    from kural.relay.session_store import FirestoreSessionStore
    from kural.relay.tools import StubDispatcher, load_declarations
    from kural.shared.config import get_settings
    from kural.shared.firestore import get_db

    s = get_settings()
    client = genai.Client(
        vertexai=True, project=s.google_cloud_project, location=s.google_cloud_location
    )
    return RelayDeps(
        settings=s,
        verifier=FirebaseVerifier(s),
        store=FirestoreSessionStore(get_db()),
        connect=lambda model, config: client.aio.live.connect(model=model, config=config),
        build_config=live_config_builder(s, load_declarations(s)),
        dispatcher=StubDispatcher(),  # T11 replaces it
    )


@app.get("/healthz")
async def healthz() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    """One client = one Live session (docs/api.md §1)."""
    await handle_ws(ws, app.state.deps if hasattr(app.state, "deps") else get_deps())
