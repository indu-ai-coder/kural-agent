"""Backoff for build-time model calls (corpus generation, enrichment, embedding).

Rate-limit and server errors (429/5xx, carried as `.code` on google.genai errors) are waited out
and retried; anything else is raised immediately. Retries here are not validation attempts.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

RETRYABLE_CODES = {429, 500, 502, 503, 504}
BACKOFF_S = (10.0, 20.0, 40.0, 80.0)


class ModelUnavailable(Exception):
    """The model kept returning rate-limit or server errors."""


async def with_backoff[T](
    call: Callable[[], Awaitable[T]], delays: tuple[float, ...] = BACKOFF_S
) -> T:
    """Run `call`; on 429/5xx wait `delays[i]` and retry; ModelUnavailable when exhausted."""
    for delay in (*delays, None):
        try:
            return await call()
        except Exception as exc:
            if getattr(exc, "code", None) not in RETRYABLE_CODES:
                raise
            if delay is None:
                raise ModelUnavailable(f"{exc.code} after {len(delays)} retries") from exc
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")
