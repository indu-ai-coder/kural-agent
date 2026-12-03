"""Ingest job (T05): corpus → chunks → enrich → embed → Firestore kb_docs / kb_chunks.

    uv run python -m kural.ingest.run --corpus data/corpus [--rebuild]

Same entrypoint as the Cloud Run Job. Idempotent: a chunk is re-enriched and re-embedded only
when its content hash (text, title, enricher model + prompt version, embedding model + dim)
changes, or with --rebuild. Chunks and documents that no longer exist are deleted.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol

from kural.ingest.chunkers import Chunk, chunk_document
from kural.ingest.corpus_docs import front_matter_errors, parse
from kural.ingest.dates import doc_date
from kural.ingest.embed import EmbedBatch, embed_all, embedding_text
from kural.ingest.enrich import Complete, Enrichment, enrich_chunk
from kural.shared import prompts

ENRICH_CONCURRENCY = 8
DOCS, CHUNKS = "kb_docs", "kb_chunks"
DOC_FIELDS = ("doc_id", "source_type", "title", "lang", "uri", "service_tags", "cabinet_ids")


class KbStore(Protocol):
    """What the ingest job needs from Firestore (a fake implements it in tests)."""

    async def chunk_hashes(self, doc_id: str) -> dict[str, str]: ...
    async def all_chunk_hashes(self) -> dict[str, dict[str, str]]: ...
    async def put_doc(self, doc: dict[str, Any]) -> None: ...
    async def put_chunks(self, chunks: list[dict[str, Any]]) -> None: ...
    async def delete_chunks(self, chunk_ids: list[str]) -> None: ...
    async def doc_ids(self) -> list[str]: ...
    async def delete_doc(self, doc_id: str) -> None: ...


@dataclass
class Models:
    """Model IDs that define the content hash."""

    enrich_model: str
    embed_model: str
    dim: int

    def fingerprint(self) -> str:
        version = prompts.available_versions("chunk_enricher")[-1]
        return f"{self.enrich_model}|chunk_enricher_v{version}|{self.embed_model}|{self.dim}"


@dataclass
class Stats:
    """What the run did."""

    docs: int = 0
    chunks: int = 0
    embedded: int = 0
    unchanged: int = 0
    deleted_chunks: int = 0
    deleted_docs: int = 0
    failed: list[str] = field(default_factory=list)
    enrich_s: float = 0.0
    embed_s: float = 0.0
    total_s: float = 0.0

    def summary(self) -> str:
        return (
            f"docs={self.docs} chunks={self.chunks} embedded={self.embedded} "
            f"unchanged={self.unchanged} deleted_chunks={self.deleted_chunks} "
            f"deleted_docs={self.deleted_docs} failed={len(self.failed)} | "
            f"enrich {self.enrich_s:.1f}s, embed {self.embed_s:.1f}s, total {self.total_s:.1f}s"
        )


def content_hash(meta: dict[str, Any], chunk: Chunk, fingerprint: str) -> str:
    """Changes whenever the chunk, its document metadata or the models/prompt change."""
    payload = json.dumps(
        [meta["title"], meta["lang"], meta["service_tags"], chunk.text, fingerprint]
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def load_corpus(corpus_dir: Path) -> tuple[list[tuple[dict, str]], list[str]]:
    """(front matter, body) per valid file, plus errors for invalid ones."""
    docs, errors, seen = [], [], set()
    for path in sorted(corpus_dir.rglob("*.md")):
        try:
            meta, body = parse(path.read_text(encoding="utf-8"))
        except ValueError as exc:
            errors.append(f"{path}: {exc}")
            continue
        problems = front_matter_errors(meta, path.stem)
        if meta.get("doc_id") in seen:
            problems.append("duplicate doc_id")
        if problems:
            errors.append(f"{path}: {'; '.join(problems)}")
            continue
        seen.add(meta["doc_id"])
        docs.append((meta, body))
    return docs, errors


def chunk_record(
    meta: dict, chunk: Chunk, enr: Enrichment, vector: list[float], digest: str
) -> dict[str, Any]:
    """kb_chunks document (contracts/data-models.md §1)."""
    return {
        "chunk_id": chunk.chunk_id,
        "doc_id": meta["doc_id"],
        "source_type": meta["source_type"],
        "title": meta["title"],
        "lang": enr.lang,
        "text": chunk.text,
        "summary_en": enr.summary_en,
        "service_tags": enr.service_tags,
        "cabinet_ids": enr.cabinet_ids,
        "safety_critical": enr.safety_critical,
        "uri": meta["uri"],
        "doc_date": meta.get("doc_date"),  # chats/tickets only (decision 42)
        "embedding": vector,
        "content_hash": digest,
        "updated_at": datetime.now(UTC),
    }


async def ingest(
    corpus_dir: Path,
    store: KbStore,
    complete: Complete,
    embed_batch: EmbedBatch,
    models: Models,
    rebuild: bool = False,
    concurrency: int = ENRICH_CONCURRENCY,
    log: Callable[[str], None] = print,
) -> Stats:
    """Run the whole pipeline; returns stats (failures are listed, not raised)."""
    t0 = time.perf_counter()
    stats = Stats()
    docs, errors = load_corpus(corpus_dir)
    stats.failed += errors
    fingerprint = models.fingerprint()
    stored = await store.all_chunk_hashes()  # one query for the whole collection
    todo: list[tuple[dict, Chunk, str]] = []
    for meta, body in docs:
        meta["doc_date"] = doc_date(meta["doc_id"], meta["source_type"], body)
        chunks = chunk_document(meta["doc_id"], meta["source_type"], body)
        stats.docs += 1
        stats.chunks += len(chunks)
        hashes = stored.get(meta["doc_id"], {})
        existing = {} if rebuild else hashes
        for chunk in chunks:
            digest = content_hash(meta, chunk, fingerprint)
            if existing.get(chunk.chunk_id) == digest:
                stats.unchanged += 1
            else:
                todo.append((meta, chunk, digest))
        stale = sorted(set(hashes) - {c.chunk_id for c in chunks})
        if stale:
            await store.delete_chunks(stale)
            stats.deleted_chunks += len(stale)
        doc = {k: meta[k] for k in DOC_FIELDS} | {"doc_date": meta["doc_date"]}
        await store.put_doc(doc | {"updated_at": datetime.now(UTC)})
    log(f"{stats.docs} docs, {stats.chunks} chunks, {len(todo)} to enrich + embed")
    await _process(todo, store, complete, embed_batch, concurrency, stats, log)
    current = {meta["doc_id"] for meta, _ in docs}
    for doc_id in sorted(set(await store.doc_ids()) - current):
        await store.delete_doc(doc_id)
        stats.deleted_docs += 1
    stats.total_s = time.perf_counter() - t0
    return stats


async def _process(todo, store, complete, embed_batch, concurrency, stats, log) -> None:  # noqa: ANN001
    """Enrich (concurrently), then embed in batches, then write."""
    if not todo:
        return
    gate = asyncio.Semaphore(concurrency)

    async def one(meta: dict, chunk: Chunk) -> Enrichment | Exception:
        async with gate:
            try:
                return await enrich_chunk(chunk, meta, complete)
            except Exception as exc:  # one bad chunk must not stop the job
                return exc

    t = time.perf_counter()
    results = await asyncio.gather(*(one(m, c) for m, c, _ in todo))
    stats.enrich_s = time.perf_counter() - t
    ok = []
    for (meta, chunk, digest), res in zip(todo, results, strict=True):
        if isinstance(res, Exception):
            stats.failed.append(f"{chunk.chunk_id}: {type(res).__name__}: {str(res)[:160]}")
        else:
            ok.append((meta, chunk, digest, res))
    t = time.perf_counter()
    vectors = await embed_all(
        [embedding_text(m["title"], c.text, e.summary_en) for m, c, _, e in ok], embed_batch
    )
    stats.embed_s = time.perf_counter() - t
    records = [chunk_record(m, c, e, v, d) for (m, c, d, e), v in zip(ok, vectors, strict=True)]
    await store.put_chunks(records)
    stats.embedded = len(records)
    log(f"enriched + embedded {len(records)} chunks")


class FirestoreKbStore:
    """KbStore on Firestore; embeddings are stored as Vector values."""

    def __init__(self, db) -> None:  # noqa: ANN001 (google.cloud.firestore.AsyncClient)
        self.db = db

    async def chunk_hashes(self, doc_id: str) -> dict[str, str]:
        from google.cloud.firestore import FieldFilter

        query = self.db.collection(CHUNKS).where(filter=FieldFilter("doc_id", "==", doc_id))
        query = query.select(["content_hash"])
        return {s.id: (s.to_dict() or {}).get("content_hash", "") for s in await query.get()}

    async def all_chunk_hashes(self) -> dict[str, dict[str, str]]:
        out: dict[str, dict[str, str]] = {}
        query = self.db.collection(CHUNKS).select(["doc_id", "content_hash"])
        for snap in await query.get():
            data = snap.to_dict() or {}
            out.setdefault(data.get("doc_id", ""), {})[snap.id] = data.get("content_hash", "")
        return out

    async def put_doc(self, doc: dict[str, Any]) -> None:
        await self.db.collection(DOCS).document(doc["doc_id"]).set(doc)

    async def put_chunks(self, chunks: list[dict[str, Any]]) -> None:
        from google.cloud.firestore_v1.vector import Vector

        for start in range(0, len(chunks), 100):  # vectors are large: keep batches modest
            batch = self.db.batch()
            for rec in chunks[start : start + 100]:
                doc = rec | {"embedding": Vector(rec["embedding"])}
                batch.set(self.db.collection(CHUNKS).document(rec["chunk_id"]), doc)
            await batch.commit()

    async def delete_chunks(self, chunk_ids: list[str]) -> None:
        for chunk_id in chunk_ids:
            await self.db.collection(CHUNKS).document(chunk_id).delete()

    async def doc_ids(self) -> list[str]:
        return [ref.id async for ref in self.db.collection(DOCS).list_documents()]

    async def delete_doc(self, doc_id: str) -> None:
        await self.delete_chunks(sorted(await self.chunk_hashes(doc_id)))
        await self.db.collection(DOCS).document(doc_id).delete()


def main(argv: list[str] | None = None) -> None:
    from kural.ingest.embed import gemini_embedder
    from kural.ingest.enrich import gemini_completer
    from kural.shared.config import get_settings
    from kural.shared.firestore import get_db

    p = argparse.ArgumentParser(description="Ingest the corpus into Firestore (kb_docs, kb_chunks)")
    p.add_argument("--corpus", type=Path, default=Path("data/corpus"))
    p.add_argument("--rebuild", action="store_true", help="re-enrich and re-embed every chunk")
    p.add_argument("--concurrency", type=int, default=ENRICH_CONCURRENCY)
    args = p.parse_args(argv)
    s = get_settings()
    target = s.firestore_emulator_host or f"{s.google_cloud_project}/{s.firestore_database}"
    print(f"ingest {args.corpus} -> Firestore {target} (rebuild={args.rebuild})")
    stats = asyncio.run(
        ingest(
            args.corpus,
            FirestoreKbStore(get_db()),
            gemini_completer(s.enrich_model_id, s.google_cloud_project, s.text_model_location),
            gemini_embedder(
                s.embedding_model_id,
                s.embedding_dim,
                s.google_cloud_project,
                s.google_cloud_location,
            ),
            Models(s.enrich_model_id, s.embedding_model_id, s.embedding_dim),
            rebuild=args.rebuild,
            concurrency=args.concurrency,
        )
    )
    for failure in stats.failed:
        print(f"FAILED {failure}")
    print(stats.summary())
    sys.exit(1 if stats.failed else 0)


if __name__ == "__main__":
    main()
