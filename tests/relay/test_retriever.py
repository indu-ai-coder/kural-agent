"""Retriever (T06): RRF, min-score, boosts, cabinet list, filters, diversity, trimming.

Unit tests use a fake embedder and a fake vector store (no live calls). The acceptance test
against real Firestore + embeddings is marked `live` (run with `uv run pytest -m live`).
"""

from __future__ import annotations

import asyncio

import pytest

from kural.relay.embedder import GeminiQueryEmbedder, is_transient, query_texts
from kural.relay.retriever import (
    NONE_RELEVANT,
    FirestoreVectorStore,
    Hit,
    Retriever,
    RetrieverOptions,
    ServiceRef,
    boosts,
    cabinet_list,
    diversify,
    rrf,
    trim,
)


def chunk(cid: str, stype: str = "sop", *, tags=("ftth",), cabs=(), safety=False, words=20) -> dict:
    return {
        "doc_id": cid.split("#")[0],
        "source_type": stype,
        "title": cid.split("#")[0],
        "lang": "en",
        "text": " ".join(f"w{i}" for i in range(words)),
        "summary_en": "s",
        "service_tags": list(tags),
        "cabinet_ids": list(cabs),
        "safety_critical": safety,
    }


def hits(*items: tuple[str, float, dict]) -> list[Hit]:
    return [Hit(cid, sim, data) for cid, sim, data in items]


class FakeEmbedder:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    async def embed(self, texts):
        self.calls.append(texts)
        return [[float(i)] for i in range(len(texts))]


class FakeStore:
    """Returns a fixed list per query vector (vector [0] = query_original, [1] = query_en)."""

    def __init__(self, lists: list[list[Hit]]) -> None:
        self.lists = lists

    async def knn(self, vector, limit):
        return self.lists[int(vector[0])][:limit]


class FakeServices:
    def __init__(self, refs: dict[str, ServiceRef]) -> None:
        self.refs = refs

    async def lookup(self, service_id):
        return self.refs.get(service_id)


SVC = {"SVC-88107": ServiceRef("ftth", "CAB-C14"), "SVC-88124": ServiceRef("dth", None)}


# ------------------------------------------------------------------ building blocks
def test_query_texts_dedupes():
    assert query_texts("ONT LOS", " ont  los ") == ["ONT LOS"]
    assert query_texts("ONT la LOS", "ONT LOS troubleshooting") == [
        "ONT la LOS",
        "ONT LOS troubleshooting",
    ]  # noqa: E501
    assert query_texts("x", "") == ["x"]


def test_rrf_sums_reciprocal_ranks():
    a = hits(("A#001", 0.9, chunk("A#001")), ("B#001", 0.8, chunk("B#001")))
    b = hits(("B#001", 0.85, chunk("B#001")), ("C#001", 0.7, chunk("C#001")))
    fused = rrf([a, b], None, k=60)
    assert [h.chunk_id for _, h in fused] == ["B#001", "A#001", "C#001"]  # B is in both lists
    assert fused[0][0] == pytest.approx(1 / 62 + 1 / 61)
    assert fused[0][1].similarity == 0.85  # best similarity kept


def test_boosts_tags_and_cabinet():
    ref = SVC["SVC-88107"]
    assert boosts(Hit("x", 0.8, chunk("x", tags=("wifi",), cabs=("CAB-C14",))), ref) == 2
    assert boosts(Hit("x", 0.8, chunk("x", tags=("dth",))), ref) == 0
    assert boosts(Hit("x", 0.8, chunk("x", tags=("dth",))), SVC["SVC-88124"]) == 1
    assert boosts(Hit("x", 0.8, chunk("x", cabs=("CAB-C14",))), ref, cabinet_ranks=5) == 6
    assert boosts(Hit("x", 0.8, chunk("x")), None) == 0


def test_cabinet_list_keeps_best_similarity_order():
    a = hits(("CHAT#001", 0.70, chunk("CHAT#001", "chat", cabs=("CAB-C14",))),
             ("SOP#001", 0.80, chunk("SOP#001")))  # fmt: skip
    b = hits(("CHAT#001", 0.72, chunk("CHAT#001", "chat", cabs=("CAB-C14",))),
             ("TKT#001", 0.75, chunk("TKT#001", "ticket", cabs=("CAB-C14",))))  # fmt: skip
    got = cabinet_list([a, b], SVC["SVC-88107"])
    assert [(h.chunk_id, h.similarity) for h in got] == [("TKT#001", 0.75), ("CHAT#001", 0.72)]
    assert cabinet_list([a, b], SVC["SVC-88124"]) == []


def test_diversify_caps_per_type_and_keeps_safety_within_the_cap():
    ordered = [Hit(f"SOP#{i:03d}", 0.9 - i / 100, chunk(f"SOP#{i:03d}")) for i in range(1, 5)]
    ordered += [Hit("CHAT#001", 0.7, chunk("CHAT#001", "chat")),
                Hit("SOP#009", 0.6, chunk("SOP#009", safety=True)),
                Hit("TKT#001", 0.5, chunk("TKT#001", "ticket"))]  # fmt: skip
    got = [h.chunk_id for h in diversify(ordered, top_k=5, cap=2, safety_window=8)]
    # safety SOP#009 replaces the lowest SOP (SOP#002), so SOPs stay at 2 and the chat stays
    assert got == ["SOP#001", "CHAT#001", "SOP#009", "TKT#001"]
    no_safety = [h.chunk_id for h in diversify(ordered, top_k=5, cap=2, safety_window=3)]
    assert no_safety == ["SOP#001", "SOP#002", "CHAT#001", "TKT#001"]


def test_diversify_safety_outside_cap_replaces_last():
    ordered = [Hit("CHAT#001", 0.9, chunk("CHAT#001", "chat")),
               Hit("TKT#001", 0.8, chunk("TKT#001", "ticket")),
               Hit("SOP#001", 0.7, chunk("SOP#001", safety=True))]  # fmt: skip
    got = [h.chunk_id for h in diversify(ordered, top_k=2, cap=2, safety_window=8)]
    assert got == ["CHAT#001", "SOP#001"]


def test_trim():
    assert trim("a b c", 5) == "a b c"
    assert trim(" ".join(["w"] * 130), 120) == " ".join(["w"] * 120) + " …"


# ------------------------------------------------------------------ search
def s01_store() -> FakeStore:
    sops = [(f"SOP#{i:03d}", 0.80 - i / 100, chunk(f"SOP#{i:03d}")) for i in range(1, 6)]
    others = [
        ("MAN#001", 0.74, chunk("MAN#001", "manual")),
        ("MAN#002", 0.73, chunk("MAN#002", "manual")),
        ("TKT#001", 0.72, chunk("TKT#001", "ticket")),
        ("TKT#002", 0.71, chunk("TKT#002", "ticket")),
    ]
    chat = ("CHAT#001", 0.66, chunk("CHAT#001", "chat", cabs=("CAB-C14",)))
    low = ("WIKI#001", 0.40, chunk("WIKI#001", "wiki", cabs=("CAB-C14",)))
    original = hits(*sops, *others, chat, low)  # chat ranks 10th, like the real S01 runs
    english = hits(*sops, *others, low)  # the English rewrite misses the chat entirely
    return FakeStore([original, english])


async def test_one_embedding_call_for_both_queries():
    emb = FakeEmbedder()
    r = Retriever(emb, s01_store(), FakeServices(SVC))
    await r.search("ONT la LOS", "ONT LOS troubleshooting", "SVC-88107")
    assert emb.calls == [["ONT la LOS", "ONT LOS troubleshooting"]]
    await r.search("same", "same")
    assert emb.calls[-1] == ["same"]


async def test_cabinet_list_brings_the_cabinet_chat_into_the_top5():
    store = s01_store()
    plain = Retriever(
        FakeEmbedder(), store, FakeServices(SVC), RetrieverOptions(cabinet_channel=False)
    )  # noqa: E501
    out = await plain.search("ONT la LOS", "ONT LOS troubleshooting", "SVC-88107")
    assert "CHAT#001" not in [i.chunk_id for i in out.result.results]
    adopted = Retriever(FakeEmbedder(), store, FakeServices(SVC))
    out = await adopted.search("ONT la LOS", "ONT LOS troubleshooting", "SVC-88107")
    ids = [i.chunk_id for i in out.result.results]
    assert "CHAT#001" in ids and ids[0].startswith("SOP")
    assert "WIKI#001" not in out.ranked  # below RETRIEVAL_MIN_SCORE: dropped before merging


async def test_unknown_service_and_no_service_mean_no_boost():
    r = Retriever(FakeEmbedder(), s01_store(), FakeServices(SVC))
    a = await r.search("q", "q2", "SVC-99999")
    b = await r.search("q", "q2", None)
    assert a.ranked == b.ranked


async def test_source_type_filter_and_empty_note():
    r = Retriever(FakeEmbedder(), s01_store(), FakeServices(SVC))
    out = await r.search("q", "q2", "SVC-88107", source_types=["chat"])
    assert [i.chunk_id for i in out.result.results] == ["CHAT#001"]
    none = await r.search("q", "q2", source_types=["wiki"])  # only below-min-score chunks
    assert none.result.results == [] and none.result.note == NONE_RELEVANT


async def test_result_shape_and_timings():
    r = Retriever(FakeEmbedder(), s01_store(), FakeServices(SVC), RetrieverOptions(snippet_words=5))
    out = await r.search("q", "q2", "SVC-88107", top_k=3)
    assert len(out.result.results) == 3
    item = out.result.results[0]
    assert item.snippet.endswith("…") and len(item.snippet.split()) == 6
    assert set(out.timings) == {"embed_ms", "knn_ms", "total_ms"}
    assert out.timings["total_ms"] >= out.timings["knn_ms"]


# ------------------------------------------------------------------ resilience
class SlowThenFast:
    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, vector, limit):
        self.calls += 1
        if self.calls == 1:
            await asyncio.sleep(1)
        return [Hit("A#001", 0.9, chunk("A#001"))]


async def test_vector_store_times_out_and_retries_once():
    store = FirestoreVectorStore(db=None, timeout_s=0.05)
    slow = SlowThenFast()
    store._knn = slow  # type: ignore[method-assign]
    assert [h.chunk_id for h in await store.knn([0.1], 5)] == ["A#001"] and slow.calls == 2


async def test_vector_store_gives_up_after_two_timeouts():
    store = FirestoreVectorStore(db=None, timeout_s=0.01)

    async def hang(vector, limit):
        await asyncio.sleep(1)

    store._knn = hang  # type: ignore[method-assign]
    with pytest.raises(TimeoutError):
        await store.knn([0.1], 5)


async def test_embedder_retries_transient_errors_once():
    emb = GeminiQueryEmbedder.__new__(GeminiQueryEmbedder)
    emb.timeout_s = 1.0
    calls = []

    async def flaky(texts):
        calls.append(texts)
        if len(calls) == 1:
            raise ConnectionError("dropped")
        return [[1.0]]

    emb._embed = flaky  # type: ignore[method-assign]
    assert await emb.embed(["q"]) == [[1.0]] and len(calls) == 2

    async def broken(texts):
        raise ValueError("bad request")

    emb._embed = broken  # type: ignore[method-assign]
    with pytest.raises(ValueError):
        await emb.embed(["q"])


def test_is_transient():
    import httpx

    class Busy(Exception):
        code = 503

    assert (
        is_transient(TimeoutError()) and is_transient(httpx.ReadError("x")) and is_transient(Busy())
    )
    assert not is_transient(ValueError())


# ------------------------------------------------------------------ live acceptance
S01_EN = "FTTH ONT LOS red light customer offline troubleshooting"
ACCEPTANCE = [
    ("SVC-88107-ல ONT-ல LOS சிவப்பு லைட் எரியுது, கஸ்டமர் ஆஃப்லைன். என்ன பண்ணணும்?", S01_EN,
     "SVC-88107", {"CHAT-20261118-NOC", "SOP-FTTH-07"}),
    ("SVC-88107, ONT la LOS red light, customer offline. Enna pannanum?", S01_EN,
     "SVC-88107", {"CHAT-20261118-NOC", "SOP-FTTH-07"}),
    ("SVC-88107 has a red LOS light on the ONT and the customer is offline. What should I do?",
     S01_EN, "SVC-88107", {"CHAT-20261118-NOC", "SOP-FTTH-07"}),
    ("The mesh node on SVC-88118 shows an amber light and the bedroom is slow. What does amber mean?",  # noqa: E501
     "mesh node amber LED meaning slow Wi-Fi in bedroom", "SVC-88118",
     {"CHAT-20261116-FLD", "MAN-MESH-01"}),
]  # fmt: skip


@pytest.mark.live
@pytest.mark.parametrize(("original", "english", "service_id", "docs"), ACCEPTANCE)
async def test_live_cross_language_acceptance(original, english, service_id, docs):
    """T06 acceptance on real Firestore + embeddings: the Tamil chat and the English source."""
    from google.cloud.firestore import AsyncClient

    from kural.relay.retriever import FirestoreServiceDirectory
    from kural.shared.config import get_settings

    s = get_settings()
    db = AsyncClient(project=s.google_cloud_project, database=s.firestore_database)
    embedder = GeminiQueryEmbedder(
        s.embedding_model_id, s.embedding_dim, s.google_cloud_project, s.google_cloud_location
    )
    retriever = Retriever(embedder, FirestoreVectorStore(db), FirestoreServiceDirectory(db))
    out = await retriever.search(original, english, service_id)
    got = {item.chunk_id.split("#")[0] for item in out.result.results}
    assert docs <= got, (got, out.timings)
