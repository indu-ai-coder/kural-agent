"""Chunk enrichment (T05): an English summary + tags from ENRICH_MODEL_ID (prompts/chunk_enricher).

The model's JSON is validated and merged with deterministic metadata: cabinet IDs are also
found by regex (they drive the retriever's boost, so they must not depend on the model alone),
unknown tags or cabinets are dropped, and the document's own tags/lang fill any gaps.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from functools import partial
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from kural.ingest.chunkers import Chunk
from kural.ingest.retry import BACKOFF_S, with_backoff
from kural.shared import prompts

PROMPT_NAME = "chunk_enricher"
KNOWN_CABINETS = [f"CAB-C{n}" for n in range(11, 17)]
CABINET_RE = re.compile(r"\bCAB-C(1[1-6])\b|\bC-?(1[1-6])\b")
SERVICE_TAGS = {"ftth", "wifi", "dth"}
LANGS = {"en", "ta", "mixed"}
Complete = Callable[[str], Awaitable[str]]  # prompt -> raw JSON


class Enrichment(BaseModel):
    """Enrichment stored on kb_chunks."""

    summary_en: str = Field(max_length=600)
    service_tags: list[str]
    cabinet_ids: list[str]
    lang: str
    safety_critical: bool


def cabinets_in(text: str) -> list[str]:
    """CAB-C11..C16 mentioned as CAB-C14, C-14 or C14."""
    return sorted({f"CAB-C{a or b}" for a, b in CABINET_RE.findall(text)})


def merge(raw: dict[str, Any], chunk: Chunk, meta: dict[str, Any]) -> Enrichment:
    """Validated enrichment: model output filtered, regex cabinets added, doc metadata as fallback."""  # noqa: E501
    tags = [t for t in raw.get("service_tags") or [] if t in SERVICE_TAGS]
    cabinets = {c for c in raw.get("cabinet_ids") or [] if c in KNOWN_CABINETS}
    lang = raw.get("lang") if raw.get("lang") in LANGS else meta["lang"]
    summary = str(raw.get("summary_en") or "").strip()
    if not summary:
        raise ValueError("empty summary_en")
    return Enrichment(
        summary_en=summary[:600],
        service_tags=sorted(set(tags or meta["service_tags"])),
        cabinet_ids=sorted(cabinets | set(cabinets_in(chunk.text))),
        lang=lang,
        safety_critical=bool(raw.get("safety_critical")),
    )


def build_prompt(template: str, chunk: Chunk, meta: dict[str, Any]) -> str:
    """Fill the enricher prompt for one chunk."""
    doc_meta = {k: meta[k] for k in ("doc_id", "source_type", "title", "lang", "service_tags")}
    values = {
        "doc_meta_json": json.dumps(doc_meta, ensure_ascii=False),
        "cabinet_ids": ", ".join(KNOWN_CABINETS),
        "chunk_text": chunk.text,
    }
    for name, value in values.items():
        template = template.replace("{{" + name + "}}", value)
    if "{{" in template:
        raise ValueError("unfilled placeholder in enricher prompt")
    return template


async def enrich_chunk(
    chunk: Chunk,
    meta: dict[str, Any],
    complete: Complete,
    template: str | None = None,
    delays: tuple[float, ...] = BACKOFF_S,
) -> Enrichment:
    """Enrich one chunk; one extra try if the JSON is unusable."""
    prompt = build_prompt(template or prompts.load(PROMPT_NAME), chunk, meta)
    error: Exception | None = None
    for _ in range(2):
        raw = await with_backoff(partial(complete, prompt), delays)
        try:
            return merge(json.loads(raw), chunk, meta)
        except (ValueError, ValidationError, TypeError, AttributeError) as exc:
            error = exc
    raise ValueError(f"{chunk.chunk_id}: unusable enrichment ({error})")


def gemini_completer(model_id: str, project: str, location: str) -> Complete:
    """JSON-mode completion with Gemini on Vertex AI."""
    from google import genai
    from google.genai import types

    client = genai.Client(vertexai=True, project=project, location=location)
    config = types.GenerateContentConfig(response_mime_type="application/json", temperature=0.0)

    async def complete(prompt: str) -> str:
        resp = await client.aio.models.generate_content(
            model=model_id, contents=prompt, config=config
        )
        return resp.text or ""

    return complete
