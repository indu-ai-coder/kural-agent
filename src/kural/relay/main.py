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

    from kural.relay.adapters import (
        get_network_ops_adapter,
        get_service_request_adapter,
        get_stock_adapter,
    )
    from kural.relay.auth import FirebaseVerifier
    from kural.relay.dispatcher import build_dispatcher
    from kural.relay.guard import ConfirmationGuard
    from kural.relay.incidents import FirestoreIncidentIndex
    from kural.relay.live_session import live_config_builder
    from kural.relay.metrics import FirestoreTurnStore, TimedAdapter
    from kural.relay.pending_store import FirestorePendingStore
    from kural.relay.retriever import FirestoreServiceDirectory
    from kural.relay.session_store import FirestoreSessionStore
    from kural.relay.tools import load_declarations
    from kural.shared.config import get_settings
    from kural.shared.firestore import get_db
    from kural.shared.logging import configure_logging

    s = get_settings()
    configure_logging(s.log_level)  # JSON lines on stdout (Cloud Logging parses them)
    db = get_db()
    # half the tool budget, so get_service still answers if this lookup is slow
    incidents = FirestoreIncidentIndex(db, timeout_s=s.tool_timeout_s / 2)
    incidents.warm()  # built inside the first WebSocket: load before the first get_service
    client = genai.Client(
        vertexai=True, project=s.google_cloud_project, location=s.google_cloud_location
    )
    # TimedAdapter: adapter time lands on the current turn's metrics (T13)
    sr, stock = TimedAdapter(get_service_request_adapter(s)), TimedAdapter(get_stock_adapter(s))
    netops = TimedAdapter(get_network_ops_adapter(s))
    directory = FirestoreServiceDirectory(db)  # cached `services`: retriever + guard cabinets
    guard = ConfirmationGuard(
        store=FirestorePendingStore(db), sr=sr, netops=netops, stock=stock, cabinets=directory,
        ttl_s=s.pending_action_ttl_s, max_writes=s.max_writes_per_session,
        answer_within_s=max(1.0, s.write_tool_timeout_s - 2),
        recheck_every_s=s.write_recheck_s, recheck_attempts=s.write_rechecks,
    )  # fmt: skip
    return RelayDeps(
        settings=s,
        verifier=FirebaseVerifier(s),
        store=FirestoreSessionStore(db),
        connect=lambda model, config: client.aio.live.connect(model=model, config=config),
        build_config=live_config_builder(s, load_declarations(s)),
        dispatcher=build_dispatcher(
            build_retriever(s, db, directory),
            sr,
            stock,
            netops,
            s.tool_timeout_s,
            incidents=incidents,
            incidents_max=s.related_incidents_max,
            incidents_max_age_days=s.related_incidents_max_age_days,
            guard=guard,
            write_timeout_s=s.write_tool_timeout_s,
        ),  # fmt: skip
        guard=guard,
        turns=FirestoreTurnStore(db),
    )


def build_retriever(s, db, directory=None):  # noqa: ANN001, ANN201
    """T06 retriever on Firestore + query embeddings (options from config)."""
    from kural.relay.embedder import GeminiQueryEmbedder
    from kural.relay.retriever import (
        FirestoreServiceDirectory,
        FirestoreVectorStore,
        Retriever,
        RetrieverOptions,
    )

    embedder = GeminiQueryEmbedder(
        s.embedding_model_id, s.embedding_dim, s.google_cloud_project, s.google_cloud_location,
        timeout_s=s.retrieval_timeout_s,
    )  # fmt: skip
    options = RetrieverOptions(top_k=s.retrieval_top_k, min_score=s.retrieval_min_score)
    store = FirestoreVectorStore(db, timeout_s=s.retrieval_timeout_s)
    return Retriever(embedder, store, directory or FirestoreServiceDirectory(db), options)


@app.get("/healthz")
@app.get("/health")  # Cloud Run reserves some paths ending in "z"; use /health there
async def healthz() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    """One client = one Live session (docs/api.md §1)."""
    await handle_ws(ws, app.state.deps if hasattr(app.state, "deps") else get_deps())
