"""ops-mock FastAPI app: mock field-ops systems for the Kural demo (T08).

    uv run uvicorn kural.ops_mock.main:app --port 8081

No auth code here: on Cloud Run the service is private and callers need IAM invoker
(Google ID token). The `/ui/*` pages are demo helpers outside the API contract.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from kural.ops_mock import routes, ui
from kural.shared.config import get_settings
from kural.shared.logging import configure_logging


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """JSON logs on stdout from startup on."""
    configure_logging(get_settings().log_level)
    yield


app = FastAPI(
    title="Field Ops Systems (mock)",
    version="2.1.0",
    description="Mock field-operations backend for the Kural demo (fictional operator).",
    lifespan=lifespan,
)
app.include_router(routes.router)
app.include_router(ui.router)
