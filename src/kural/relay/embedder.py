"""Query embeddings for the retriever: ONE call for query_original + query_en (RETRIEVAL_QUERY).

No LLM generation here; embeddings only (CLAUDE.md §2: one LLM in the hot path).
"""

from __future__ import annotations

import asyncio
from typing import Protocol

QUERY_TASK = "RETRIEVAL_QUERY"


class QueryEmbedder(Protocol):
    """Embeds one or more query strings in a single call (fakes implement it in tests)."""

    async def embed(self, texts: list[str]) -> list[list[float]]: ...


class GeminiQueryEmbedder:
    """EMBEDDING_MODEL_ID on Vertex AI in GOOGLE_CLOUD_LOCATION (next to Firestore)."""

    def __init__(
        self, model_id: str, dim: int, project: str, location: str, timeout_s: float = 4.0
    ) -> None:
        from google import genai
        from google.genai import types

        self.model_id = model_id
        self.timeout_s = timeout_s
        self._client = genai.Client(vertexai=True, project=project, location=location)
        self._config = types.EmbedContentConfig(task_type=QUERY_TASK, output_dimensionality=dim)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed with a timeout; one retry on a timeout or a dropped connection."""
        for attempt in (1, 2):
            try:
                return await asyncio.wait_for(self._embed(texts), self.timeout_s)
            except Exception as exc:
                if attempt == 2 or not is_transient(exc):
                    raise
        raise AssertionError("unreachable")

    async def _embed(self, texts: list[str]) -> list[list[float]]:
        resp = await self._client.aio.models.embed_content(
            model=self.model_id, contents=texts, config=self._config
        )
        return [list(e.values or []) for e in resp.embeddings or []]


def is_transient(exc: BaseException) -> bool:
    """Timeouts, dropped connections and 429/5xx are worth one retry."""
    if isinstance(exc, (TimeoutError, ConnectionError)):
        return True
    if getattr(exc, "code", None) in (429, 500, 502, 503, 504):
        return True
    return type(exc).__module__.split(".")[0].rstrip("0123456789") in ("httpx", "httpcore")


def query_texts(query_original: str, query_en: str) -> list[str]:
    """The strings to embed: both, or one if they are the same (ignoring case/space)."""
    a, b = query_original.strip(), query_en.strip()
    if not b or " ".join(a.casefold().split()) == " ".join(b.casefold().split()):
        return [a]
    return [a, b]
