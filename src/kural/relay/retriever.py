"""Retriever for `search_knowledge` (T06): dual query → KNN → min-score → boost → RRF → diversity.

1. ONE embedding call for query_original + query_en (RETRIEVAL_QUERY).
2. Unfiltered KNN per query (limit 20, COSINE); similarity = 1 − distance; hits below
   RETRIEVAL_MIN_SCORE are dropped from each list *before* merging.
3. Python-side filters: `source_types` keeps only those types. With a `service_id`, chunks whose
   service tags fit the service (ftth → ftth/wifi, dth → dth) or whose cabinet_ids contain its
   cabinet move ahead one rank per match (a boost, never an exclusion), and the retrieved chunks
   on the service's cabinet form an extra ranked list (decision 36: the +1-rank boost alone left
   the Tamil CAB-C14 NOC chat at rank 16–20 for S01). Reciprocal Rank Fusion (k = 60) merges all
   lists.
4. Diversity: at most 2 chunks per source_type; a safety_critical chunk in the top 8 is always
   kept, swapped for the lowest chunk of its own type so the cap still holds.
5. Snippets trimmed to 120 words. No LLM anywhere in here.

Every step can be switched off (`RetrieverOptions`) so its effect can be measured.
"""

from __future__ import annotations

import asyncio
import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Protocol

from kural.relay.embedder import QueryEmbedder, query_texts
from kural.shared.models import SearchKnowledgeResult, SearchResultItem

SERVICE_TAG_MATCH = {"ftth": {"ftth", "wifi"}, "dth": {"dth"}}
NONE_RELEVANT = "none relevant"


@dataclass(frozen=True)
class Hit:
    """One KNN result."""

    chunk_id: str
    similarity: float
    data: dict[str, Any]


@dataclass(frozen=True)
class ServiceRef:
    """What the boost needs to know about a service."""

    service_type: str
    cabinet_id: str | None


class VectorStore(Protocol):
    """Nearest chunks to a vector (Firestore in production, a fake in tests)."""

    async def knn(self, vector: list[float], limit: int) -> list[Hit]: ...


class ServiceDirectory(Protocol):
    """Service type and cabinet by service ID (cached)."""

    async def lookup(self, service_id: str) -> ServiceRef | None: ...


@dataclass(frozen=True)
class RetrieverOptions:
    """Algorithm switches and sizes (defaults = the T06 spec)."""

    top_k: int = 5
    min_score: float = 0.55
    dual: bool = True
    boost: bool = True
    diversity: bool = True
    tag_boost_ranks: int = 1
    cabinet_boost_ranks: int = 1
    cabinet_channel: bool = True  # the service's cabinet as an extra RRF list (decision 36)
    knn_limit: int = 20
    rrf_k: int = 60
    per_type_cap: int = 2
    safety_window: int = 8
    snippet_words: int = 120


@dataclass
class SearchOutcome:
    """The tool result plus timings and the fused ranking (for metrics and evaluation)."""

    result: SearchKnowledgeResult
    timings: dict[str, float]
    ranked: list[str] = field(default_factory=list)
    top_similarity: float | None = None  # best raw cosine before filtering (diagnostics)


def cabinet_match(hit: Hit, ref: ServiceRef | None) -> bool:
    """The chunk is tagged with the asked-about service's street cabinet."""
    return bool(ref and ref.cabinet_id and ref.cabinet_id in (hit.data.get("cabinet_ids") or []))


def boosts(hit: Hit, ref: ServiceRef | None, tag_ranks: int = 1, cabinet_ranks: int = 1) -> int:
    """Rank positions a chunk moves ahead for the asked-about service."""
    if ref is None:
        return 0
    tags = set(hit.data.get("service_tags") or [])
    tag_match = bool(tags & SERVICE_TAG_MATCH.get(ref.service_type, set()))
    return tag_ranks * int(tag_match) + cabinet_ranks * int(cabinet_match(hit, ref))


def cabinet_list(lists: list[list[Hit]], ref: ServiceRef | None) -> list[Hit]:
    """Retrieved chunks on the service's cabinet, best similarity first (an extra RRF list)."""
    best: dict[str, Hit] = {}
    for hits in lists:
        for hit in hits:
            if cabinet_match(hit, ref) and (
                hit.chunk_id not in best or hit.similarity > best[hit.chunk_id].similarity
            ):
                best[hit.chunk_id] = hit
    return sorted(best.values(), key=lambda h: (-h.similarity, h.chunk_id))


def rrf(
    lists: list[list[Hit]],
    ref: ServiceRef | None,
    k: int,
    tag_ranks: int = 1,
    cabinet_ranks: int = 1,
) -> list[tuple[float, Hit]]:
    """Reciprocal Rank Fusion with the boost applied as a better effective rank."""
    scores: dict[str, float] = {}
    best: dict[str, Hit] = {}
    for hits in lists:
        for rank, hit in enumerate(hits, start=1):
            effective = max(1, rank - boosts(hit, ref, tag_ranks, cabinet_ranks))
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (k + effective)
            if hit.chunk_id not in best or hit.similarity > best[hit.chunk_id].similarity:
                best[hit.chunk_id] = hit
    fused = [(score, best[cid]) for cid, score in scores.items()]
    fused.sort(key=lambda sh: (-sh[0], -sh[1].similarity, sh[1].chunk_id))
    return fused


def diversify(ordered: list[Hit], top_k: int, cap: int, safety_window: int) -> list[Hit]:
    """At most `cap` per source_type; keep a safety chunk that is in the first `safety_window`."""
    chosen: list[Hit] = []
    per_type: Counter[str] = Counter()
    for hit in ordered:
        if len(chosen) == top_k:
            break
        stype = hit.data.get("source_type", "")
        if per_type[stype] < cap:
            chosen.append(hit)
            per_type[stype] += 1
    if not any(h.data.get("safety_critical") for h in chosen):
        safety = next((h for h in ordered[:safety_window] if h.data.get("safety_critical")), None)
        if safety is not None:
            stype = safety.data.get("source_type", "")
            same_type = [h for h in chosen if h.data.get("source_type") == stype]
            if per_type[stype] >= cap and same_type:
                chosen.remove(same_type[-1])  # keep the type cap: swap within the type
            elif len(chosen) == top_k:
                chosen.pop()
            chosen.append(safety)
            rank = {h.chunk_id: i for i, h in enumerate(ordered)}
            chosen.sort(key=lambda h: rank[h.chunk_id])
            if len(chosen) < top_k:  # a swap freed no slot, but fill one if the list is short
                for hit in ordered:
                    if hit not in chosen and per_type[hit.data.get("source_type", "")] < cap:
                        chosen.append(hit)
                        break
                chosen.sort(key=lambda h: rank[h.chunk_id])
    return chosen


def trim(text: str, words: int) -> str:
    """First `words` words (with an ellipsis if cut)."""
    parts = text.split()
    return " ".join(parts) if len(parts) <= words else " ".join(parts[:words]) + " …"


def to_item(hit: Hit, words: int) -> SearchResultItem:
    d = hit.data
    return SearchResultItem(
        chunk_id=hit.chunk_id,
        source_type=d["source_type"],
        title=d["title"],
        lang=d["lang"],
        snippet=trim(d.get("text", ""), words),
        safety_critical=bool(d.get("safety_critical")),
    )


class Retriever:
    """search_knowledge backend."""

    def __init__(
        self,
        embedder: QueryEmbedder,
        store: VectorStore,
        services: ServiceDirectory | None = None,
        options: RetrieverOptions | None = None,
    ) -> None:
        self.embedder = embedder
        self.store = store
        self.services = services
        self.options = options or RetrieverOptions()

    async def search(
        self,
        query_original: str,
        query_en: str,
        service_id: str | None = None,
        source_types: list[str] | None = None,
        top_k: int | None = None,
    ) -> SearchOutcome:
        """Ranked, diverse, trimmed knowledge chunks for one question."""
        o = self.options
        t0 = time.perf_counter()
        texts = query_texts(query_original, query_en) if o.dual else [query_original]
        ref_task = asyncio.create_task(self._service(service_id))
        vectors = await self.embedder.embed(texts)
        t1 = time.perf_counter()
        lists = await asyncio.gather(*(self.store.knn(v, o.knn_limit) for v in vectors))
        t2 = time.perf_counter()
        ref = await ref_task
        top_similarity = max((h.similarity for hits in lists for h in hits), default=None)
        lists = [
            [h for h in hits if h.similarity >= o.min_score and _type_ok(h, source_types)]
            for hits in lists
        ]
        ref = ref if o.boost else None
        if o.cabinet_channel and ref is not None:
            lists = [*lists, cabinet_list(lists, ref)]
        fused = rrf(lists, ref, o.rrf_k, o.tag_boost_ranks, o.cabinet_boost_ranks)
        ordered = [hit for _, hit in fused]
        k = top_k or o.top_k
        chosen = (
            diversify(ordered, k, o.per_type_cap, o.safety_window) if o.diversity else ordered[:k]
        )  # noqa: E501
        items = [to_item(h, o.snippet_words) for h in chosen]
        result = SearchKnowledgeResult(results=items, note=None if items else NONE_RELEVANT)
        timings = {
            "embed_ms": round((t1 - t0) * 1000, 1),
            "knn_ms": round((t2 - t1) * 1000, 1),
            "total_ms": round((time.perf_counter() - t0) * 1000, 1),
        }
        return SearchOutcome(result, timings, [h.chunk_id for h in ordered], top_similarity)

    async def _service(self, service_id: str | None) -> ServiceRef | None:
        if not service_id or self.services is None or not self.options.boost:
            return None
        return await self.services.lookup(service_id)


def _type_ok(hit: Hit, source_types: list[str] | None) -> bool:
    return not source_types or hit.data.get("source_type") in source_types


# ------------------------------------------------------------------ Firestore implementations
CHUNK_FIELDS = (
    "doc_id", "source_type", "title", "lang", "text", "summary_en",
    "service_tags", "cabinet_ids", "safety_critical", "doc_date",
)  # fmt: skip
DISTANCE_FIELD = "distance"


class FirestoreVectorStore:
    """KNN over kb_chunks.embedding (flat index, COSINE)."""

    def __init__(self, db, collection: str = "kb_chunks", timeout_s: float = 4.0) -> None:  # noqa: ANN001
        self.db = db
        self.collection = collection
        self.timeout_s = timeout_s

    async def knn(self, vector: list[float], limit: int) -> list[Hit]:
        """KNN with a timeout and one retry: a hung stream must not stall the voice turn."""
        for attempt in (1, 2):
            try:
                return await asyncio.wait_for(self._knn(vector, limit), self.timeout_s)
            except TimeoutError:
                if attempt == 2:
                    raise
        raise AssertionError("unreachable")

    async def _knn(self, vector: list[float], limit: int) -> list[Hit]:
        from google.cloud.firestore_v1.base_vector_query import DistanceMeasure
        from google.cloud.firestore_v1.vector import Vector

        # "distance" must be in the projection, or Firestore drops the computed field
        query = (
            self.db.collection(self.collection)
            .select([*CHUNK_FIELDS, DISTANCE_FIELD])
            .find_nearest(
                vector_field="embedding",
                query_vector=Vector(vector),
                distance_measure=DistanceMeasure.COSINE,
                limit=limit,
                distance_result_field=DISTANCE_FIELD,
            )
        )
        hits = []
        for snap in await query.get():
            data = snap.to_dict() or {}
            if DISTANCE_FIELD not in data:  # fail loudly: a silent 0 similarity hides every hit
                raise RuntimeError(f"{snap.id}: KNN result without {DISTANCE_FIELD}")
            hits.append(Hit(snap.id, 1.0 - float(data.pop(DISTANCE_FIELD)), data))
        return hits


class FirestoreServiceDirectory:
    """Reads `services` once (30 docs) and serves lookups from memory."""

    def __init__(self, db) -> None:  # noqa: ANN001 (AsyncClient)
        self.db = db
        self._cache: dict[str, ServiceRef] | None = None
        self._lock = asyncio.Lock()

    async def lookup(self, service_id: str) -> ServiceRef | None:
        return (await self._services()).get(service_id)

    async def known_cabinet(self, cabinet_id: str) -> bool:
        """A cabinet some service is on (the guard's domain check, data-models §4)."""
        return any(ref.cabinet_id == cabinet_id for ref in (await self._services()).values())

    async def _services(self) -> dict[str, ServiceRef]:
        async with self._lock:
            if self._cache is None:
                snaps = await self.db.collection("services").get()
                self._cache = {
                    s.id: ServiceRef(d.get("service_type", ""), d.get("cabinet_id"))
                    for s in snaps
                    if (d := s.to_dict() or {})
                }
        return self._cache
