"""Document embeddings (T05): EMBEDDING_MODEL_ID, task RETRIEVAL_DOCUMENT, EMBEDDING_DIM, batched.

Embedded text = title + "\\n" + chunk text + "\\n" + summary_en (the English summary helps
Tamil chunks match English questions and the reverse).
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from functools import partial

from kural.ingest.retry import BACKOFF_S, with_backoff

BATCH = 50
DOCUMENT_TASK = "RETRIEVAL_DOCUMENT"
EmbedBatch = Callable[[list[str]], Awaitable[list[list[float]]]]


def embedding_text(title: str, text: str, summary_en: str) -> str:
    """What gets embedded for a chunk."""
    return f"{title}\n{text}\n{summary_en}"


async def embed_all(
    texts: list[str], embed_batch: EmbedBatch, batch: int = BATCH, delays=BACKOFF_S
) -> list[list[float]]:  # noqa: ANN001
    """Embed texts in batches (with 429/5xx backoff); order is preserved."""
    vectors: list[list[float]] = []
    for start in range(0, len(texts), batch):
        part = texts[start : start + batch]
        got = await with_backoff(partial(embed_batch, part), delays)
        if len(got) != len(part):
            raise ValueError(f"embedding count {len(got)} != {len(part)}")
        vectors.extend(got)
    return vectors


def gemini_embedder(model_id: str, dim: int, project: str, location: str) -> EmbedBatch:
    """Batch embedder on Vertex AI (async)."""
    from google import genai
    from google.genai import types

    client = genai.Client(vertexai=True, project=project, location=location)
    config = types.EmbedContentConfig(task_type=DOCUMENT_TASK, output_dimensionality=dim)

    async def embed_batch(texts: list[str]) -> list[list[float]]:
        resp = await client.aio.models.embed_content(model=model_id, contents=texts, config=config)
        return [list(e.values or []) for e in resp.embeddings or []]

    return embed_batch
