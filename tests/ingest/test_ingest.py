"""T05 ingest: chunking, enrichment merge, batching, hash skip, pruning (no live model calls)."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from kural.ingest.chunkers import (
    Chunk,
    chat_groups,
    chunk_chat,
    chunk_document,
    is_heading,
    merge_small,
    sections,
    split_long,
    tokens,
)
from kural.ingest.corpus_docs import fact_status, parse
from kural.ingest.corpus_spec import scenario_specs
from kural.ingest.embed import embed_all, embedding_text
from kural.ingest.enrich import build_prompt, cabinets_in, enrich_chunk, merge
from kural.ingest.run import Models, content_hash, ingest, load_corpus
from kural.ingest.seed_data import build_all, load_scenarios

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data/corpus"
META = {
    "doc_id": "SOP-FTTH-07",
    "source_type": "sop",
    "title": "SOP-FTTH-07 ONT LOS",
    "lang": "en",
    "service_tags": ["ftth"],
}


# ------------------------------------------------------------------ chunking
@pytest.mark.parametrize(
    ("line", "heading"),
    [
        ("## 2. Symptoms", True),
        ("**3. Common Error Codes**", True),
        ("1 Safety", True),
        ("4. Corrective actions", True),
        ("2 h outage was reported by the NOC team for the whole of CAB-C14 cabinet", False),
        ("- ONT-GPON (GPON dual-band ONT)", False),
        ("Plain sentence.", False),
    ],
)
def test_heading_styles(line, heading):
    assert is_heading(line) is heading


def test_sections_merge_and_split():
    body = "1 Safety\n" + "word " * 30 + "\n\n2 Checks\n" + "word " * 60 + "\n\n3 Parts\n- A\n- B"
    parts = sections(body)
    assert [p.splitlines()[0] for p in parts] == ["1 Safety", "2 Checks", "3 Parts"]
    merged = merge_small(parts)
    assert len(merged) == 1  # 31 words carried into Checks, the tiny last one merged back
    assert merged[0].startswith("1 Safety") and merged[0].endswith("- B")
    long = " ".join(f"w{i}" for i in range(800))
    pieces = split_long(long)
    assert all(tokens(p) <= 450 for p in pieces) and len(pieces) == 3
    first, second = pieces[0].split(), pieces[1].split()
    assert first[-38:] == second[:38]  # ~50-token overlap
    assert split_long("short text") == ["short text"]


@pytest.mark.parametrize(
    ("n", "sizes"), [(3, [3]), (10, [10]), (12, [6, 6]), (23, [8, 8, 7]), (30, [10, 10, 10])]
)
def test_chat_groups(n, sizes):
    assert chat_groups(n) == sizes


def test_chat_never_splits_a_message():
    lines = [f"[2026-11-18 22:{i:02d}] K (NOC night): msg {i}" for i in range(12)]
    lines.insert(3, "continued line of message 2")
    chunks = chunk_chat("CHAT-1", "\n".join(lines))
    assert [c.chunk_id for c in chunks] == ["CHAT-1#001", "CHAT-1#002"]
    assert "msg 2\ncontinued line of message 2" in chunks[0].text
    assert sum(c.text.count("[2026") for c in chunks) == 12


def test_ticket_is_one_chunk():
    (chunk,) = chunk_document("TKT-1", "ticket", "Ticket ID: TKT-1\nRoot cause: x\n")
    assert (chunk.chunk_id, chunk.text) == ("TKT-1#001", "Ticket ID: TKT-1\nRoot cause: x")


def _corpus_chunks() -> dict[str, list[Chunk]]:
    out = {}
    for meta, body in load_corpus(CORPUS)[0]:
        out[meta["doc_id"]] = chunk_document(meta["doc_id"], meta["source_type"], body)
    return out


def test_real_corpus_chunks_are_bounded_and_unique():
    docs, errors = load_corpus(CORPUS)
    assert errors == [] and len(docs) == 43
    chunks = [c for cs in _corpus_chunks().values() for c in cs]
    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert all(tokens(c.text) <= 450 for c in chunks)
    assert all(len(c.text.split()) >= 15 for c in chunks)


def test_every_scenario_fact_lands_whole_in_one_chunk():
    """A fact split across two chunks would be hard to retrieve and to cite."""
    chunks = _corpus_chunks()
    spec_path = ROOT / "data/spec/scenarios.yaml"
    services = {s["service_id"]: s for s in build_all(spec_path)["services"]}
    for spec in scenario_specs(load_scenarios(spec_path), services):
        for fact in spec.facts:
            hits = [c for c in chunks[spec.doc_id] if fact_status(fact, c.text, spec.lang)[0]]
            assert hits, f"{spec.doc_id}: fact not inside any single chunk: {fact[:60]}"


# ------------------------------------------------------------------ enrichment
CHUNK = Chunk("CHAT-20261118-NOC", 1, "22:40-க்கு C-14 splitter alarm, 9 customers LOS")


def test_merge_filters_and_adds_regex_cabinets():
    raw = {
        "summary_en": "Splitter alarm on CAB-C14, 9 customers in LOS",
        "service_tags": ["ftth", "fiber", "wifi"],
        "cabinet_ids": ["CAB-C99", "CAB-C11"],
        "lang": "tamil",
        "safety_critical": "yes",
    }
    meta = META | {"lang": "ta"}
    enr = merge(raw, CHUNK, meta)
    assert enr.service_tags == ["ftth", "wifi"]
    assert enr.cabinet_ids == ["CAB-C11", "CAB-C14"]  # model's valid one + regex
    assert enr.lang == "ta" and enr.safety_critical is True
    fallback = merge({"summary_en": "x"}, Chunk("X", 1, "no cabinet"), META)
    assert (
        fallback.service_tags == ["ftth"] and fallback.cabinet_ids == [] and fallback.lang == "en"
    )
    with pytest.raises(ValueError):
        merge({"summary_en": " "}, CHUNK, META)


def test_cabinets_in():
    assert cabinets_in("CAB-C14 and C-16, c15 no, C11 yes, C19 no") == [
        "CAB-C11",
        "CAB-C14",
        "CAB-C16",
    ]  # noqa: E501


def test_build_prompt_fills_everything():
    prompt = build_prompt("{{doc_meta_json}} | {{cabinet_ids}} | {{chunk_text}}", CHUNK, META)
    assert "SOP-FTTH-07" in prompt and "CAB-C16" in prompt and "splitter alarm" in prompt
    with pytest.raises(ValueError):
        build_prompt("{{unknown}}", CHUNK, META)


class RateLimited(Exception):
    code = 429


async def test_enrich_retries_bad_json_and_rate_limits():
    replies = iter(["not json", json.dumps({"summary_en": "ok", "lang": "en"})])
    calls = []

    async def complete(prompt: str) -> str:
        calls.append(prompt)
        if len(calls) == 1:
            raise RateLimited()
        return next(replies)

    enr = await enrich_chunk(CHUNK, META, complete, template="{{chunk_text}}", delays=(0,))
    assert enr.summary_en == "ok" and len(calls) == 3

    async def always_bad(prompt: str) -> str:
        return "[]"

    with pytest.raises(ValueError, match="unusable enrichment"):
        await enrich_chunk(CHUNK, META, always_bad, template="{{chunk_text}}")


# ------------------------------------------------------------------ embedding
async def test_embed_all_batches_in_order():
    seen = []

    async def embed_batch(texts):
        seen.append(len(texts))
        return [[float(t.split()[-1])] for t in texts]

    vectors = await embed_all([f"t {i}" for i in range(7)], embed_batch, batch=3)
    assert seen == [3, 3, 1] and vectors == [[float(i)] for i in range(7)]

    async def short(texts):
        return []

    with pytest.raises(ValueError, match="count"):
        await embed_all(["a"], short)
    assert embedding_text("T", "body", "sum") == "T\nbody\nsum"


# ------------------------------------------------------------------ pipeline
def test_content_hash_changes_with_text_metadata_and_models():
    chunk = Chunk("SOP-FTTH-07", 1, "text")
    base = content_hash(META, chunk, "m1")
    assert base == content_hash(META, chunk, "m1")
    assert base != content_hash(META, Chunk("SOP-FTTH-07", 1, "text2"), "m1")
    assert base != content_hash(META | {"title": "new"}, chunk, "m1")
    assert base != content_hash(META, chunk, "m2")


class FakeStore:
    def __init__(self) -> None:
        self.docs: dict[str, dict] = {}
        self.chunks: dict[str, dict] = {}

    async def chunk_hashes(self, doc_id):
        return {k: v["content_hash"] for k, v in self.chunks.items() if v["doc_id"] == doc_id}

    async def all_chunk_hashes(self):
        out: dict[str, dict[str, str]] = {}
        for k, v in self.chunks.items():
            out.setdefault(v["doc_id"], {})[k] = v["content_hash"]
        return out

    async def put_doc(self, doc):
        self.docs[doc["doc_id"]] = doc

    async def put_chunks(self, chunks):
        self.chunks.update({c["chunk_id"]: c for c in chunks})

    async def delete_chunks(self, chunk_ids):
        for cid in chunk_ids:
            self.chunks.pop(cid, None)

    async def doc_ids(self):
        return list(self.docs)

    async def delete_doc(self, doc_id):
        await self.delete_chunks(list(await self.chunk_hashes(doc_id)))
        self.docs.pop(doc_id)


async def fake_complete(prompt: str) -> str:
    return json.dumps({"summary_en": "summary", "service_tags": [], "lang": "en"})


async def fake_embed(texts):
    return [[0.1, 0.2] for _ in texts]


MODELS = Models("enrich-x", "embed-y", 2)


@pytest.fixture
def small_corpus(tmp_path) -> Path:
    for rel in ("sop/SOP-FTTH-07.md", "chat/CHAT-20261118-NOC.md", "ticket/TKT-5521.md"):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(CORPUS / rel, tmp_path / rel)
    return tmp_path


async def run(corpus, store, **kw):
    return await ingest(corpus, store, fake_complete, fake_embed, MODELS, log=lambda m: None, **kw)


async def test_ingest_then_skip_unchanged_then_update(small_corpus):
    store = FakeStore()
    first = await run(small_corpus, store)
    assert (first.docs, first.embedded, first.unchanged, first.failed) == (3, first.chunks, 0, [])
    rec = store.chunks["SOP-FTTH-07#001"]
    assert rec["embedding"] == [0.1, 0.2] and rec["summary_en"] == "summary"
    assert rec["service_tags"] == ["ftth"] and len(rec["content_hash"]) == 64
    assert store.docs["TKT-5521"]["cabinet_ids"] == ["CAB-C14"]

    again = await run(small_corpus, store)
    assert (again.embedded, again.unchanged) == (0, first.chunks)

    path = small_corpus / "ticket/TKT-5521.md"
    path.write_text(
        path.read_text(encoding="utf-8").replace("2 h outage", "2 h outage (verified)"), "utf-8"
    )  # noqa: E501
    changed = await run(small_corpus, store)
    assert (changed.embedded, changed.unchanged) == (1, first.chunks - 1)

    rebuilt = await run(small_corpus, store, rebuild=True)
    assert rebuilt.embedded == first.chunks


async def test_ingest_prunes_stale_chunks_and_removed_docs(small_corpus):
    store = FakeStore()
    await run(small_corpus, store)
    sop = small_corpus / "sop/SOP-FTTH-07.md"
    meta, body = parse(sop.read_text(encoding="utf-8"))
    sop.write_text(sop.read_text(encoding="utf-8").split("2 Symptoms")[0] + "\n", "utf-8")
    (small_corpus / "chat/CHAT-20261118-NOC.md").unlink()
    stats = await run(small_corpus, store)
    assert stats.deleted_docs == 1 and "CHAT-20261118-NOC" not in store.docs
    assert stats.deleted_chunks >= 3
    assert sorted(k for k in store.chunks if k.startswith("SOP-FTTH-07")) == ["SOP-FTTH-07#001"]


async def test_ingest_reports_bad_files_and_failed_enrichment(small_corpus):
    (small_corpus / "wiki").mkdir()
    (small_corpus / "wiki/BROKEN.md").write_text("no front matter", "utf-8")

    async def picky(prompt: str) -> str:
        if "Ticket ID" in prompt:
            return "nope"
        return await fake_complete(prompt)

    store = FakeStore()
    stats = await ingest(small_corpus, store, picky, fake_embed, MODELS, log=lambda m: None)
    assert any("BROKEN.md" in f for f in stats.failed)
    assert any(f.startswith("TKT-5521#001") for f in stats.failed)
    assert "TKT-5521#001" not in store.chunks and "SOP-FTTH-07#001" in store.chunks


async def test_firestore_store_on_emulator(emulator_host, monkeypatch, small_corpus):
    import uuid

    from google.cloud.firestore import AsyncClient
    from google.cloud.firestore_v1.vector import Vector

    from kural.ingest.run import FirestoreKbStore

    monkeypatch.setenv("FIRESTORE_EMULATOR_HOST", emulator_host)
    db = AsyncClient(project=f"demo-kural-{uuid.uuid4().hex[:10]}")
    store = FirestoreKbStore(db)
    stats = await run(small_corpus, store)
    assert stats.failed == [] and sorted(await store.doc_ids()) == [
        "CHAT-20261118-NOC",
        "SOP-FTTH-07",
        "TKT-5521",
    ]
    snap = await db.collection("kb_chunks").document("SOP-FTTH-07#001").get()
    assert isinstance(snap.get("embedding"), Vector)
    assert len(await store.chunk_hashes("SOP-FTTH-07")) == stats.chunks - 2
    await store.delete_doc("TKT-5521")
    assert "TKT-5521" not in await store.doc_ids() and await store.chunk_hashes("TKT-5521") == {}
    again = await run(small_corpus, store)
    assert again.embedded == 1 and again.unchanged == stats.chunks - 1  # only the re-added ticket
    db.close()


def test_vector_index_command():
    import sys

    sys.path.insert(0, str(ROOT / "scripts"))
    from create_vector_index import create_command

    cmd = create_command("p", "(default)", 768)
    assert "--collection-group=kb_chunks" in cmd and "--async" in cmd
    assert 'field-path=embedding,vector-config={"dimension":"768","flat":"{}"}' in cmd[-2]
