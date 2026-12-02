"""T07 Recall@5 harness: metrics, slices, cross-language, report markers (no live calls)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from kural.eval.recall import (
    END,
    MODES,
    START,
    GoldQuery,
    ModeReport,
    QueryResult,
    evaluate,
    load_gold,
    render,
    write_section,
)
from kural.relay.retriever import SearchOutcome
from kural.shared.models import SearchKnowledgeResult, SearchResultItem

ROOT = Path(__file__).resolve().parents[2]
DOC_LANG = {"SOP-A": "en", "CHAT-B": "ta", "WIKI-C": "mixed", "TKT-D": "en"}


def gold(qid: str, lang: str, chunks: list[str], service: str | None = None) -> GoldQuery:
    return GoldQuery(id=qid, scenario_id="S01", lang=lang, service_id=service, query=f"q {qid}",
                     query_en_ref=f"en {qid}", gold_chunk_ids=chunks)  # fmt: skip


def result(g: GoldQuery, top: list[str], sim: float = 0.8) -> QueryResult:
    return QueryResult(g, top, {"total_ms": 100.0, "embed_ms": 40.0, "knn_ms": 50.0}, sim)


def test_recall_chunk_and_doc_level():
    g = gold("Q1", "ta", ["SOP-A#001", "CHAT-B#001"])
    r = result(g, ["SOP-A#002", "CHAT-B#001", "X#001"])
    assert r.chunk_recall() == 0.5  # SOP-A#001 missing
    assert r.doc_recall() == 1.0  # but SOP-A is there through another chunk


def test_cross_language_gold_excludes_mixed_docs():
    ta = result(gold("Q1", "tanglish", ["SOP-A#001", "CHAT-B#001", "WIKI-C#001"]), [])
    assert ta.cross_gold(DOC_LANG) == ["SOP-A#001"]  # English source for a Tamil-side query
    en = result(gold("Q2", "en", ["SOP-A#001", "CHAT-B#001"]), [])
    assert en.cross_gold(DOC_LANG) == ["CHAT-B#001"]  # Tamil chat for an English query


def test_mode_report_slices_and_unanswerable_are_excluded():
    rows = [
        result(gold("Q1", "ta", ["SOP-A#001"], "SVC-1"), ["SOP-A#001"]),
        result(gold("Q2", "en", ["CHAT-B#001", "TKT-D#001"]), ["CHAT-B#001"]),
        result(gold("Q3", "en", []), ["SOP-A#001"], sim=0.6),  # unanswerable
    ]
    rep = ModeReport("m", rows)
    assert rep.recall() == pytest.approx(0.75)
    assert rep.recall(lambda r: bool(r.gold.service_id)) == 1.0
    assert rep.recall(lambda r: not r.gold.service_id) == 0.5
    assert rep.cross_recall(DOC_LANG, lambda r: r.gold.lang == "en") == (1.0, 1)
    assert rep.latency() == (100.0, 100.0)


def test_render_and_markers(tmp_path):
    rows = [
        result(gold("Q1", "ta", ["SOP-A#001"], "SVC-1"), ["SOP-A#001"]),
        result(gold("Q2", "en", ["CHAT-B#001", "TKT-D#001"]), ["CHAT-B#001"]),
        result(gold("Q3", "en", []), [], sim=0.6),
    ]
    section = render([ModeReport("step0", rows), ModeReport("adopted+en", rows)], DOC_LANG,
                     Path("data/eval/gold_queries.jsonl"), "note")  # fmt: skip
    assert section.startswith(START) and section.rstrip().endswith(END)
    assert "| All answerable | 2 | 0.75 | 0.75 |" in section
    assert "| step0 | 1/1 |" in section  # the unanswerable query returned nothing
    assert "Q2 (en, no service): missing TKT-D#001" in section

    report = tmp_path / "eval-report.md"
    report.write_text("# Report\n\n## Summary\nkeep me\n", encoding="utf-8")
    write_section(report, section)
    write_section(report, section.replace("0.75", "0.99"))  # re-run replaces, not appends
    text = report.read_text(encoding="utf-8")
    assert text.count(START) == 1 and "0.99" in text and "keep me" in text


class FakeRetriever:
    def __init__(self, top: dict[str, list[str]]) -> None:
        self.top = top
        self.calls: list[tuple] = []

    async def search(self, original, english, service_id):
        self.calls.append((original, english, service_id))
        items = [
            SearchResultItem(chunk_id=c, source_type="sop", title="t", lang="en", snippet="s")
            for c in self.top.get(original, [])
        ]
        return SearchOutcome(
            SearchKnowledgeResult(results=items),
            {"total_ms": 1, "embed_ms": 1, "knn_ms": 1},
            [],
            0.7,
        )


async def test_evaluate_uses_query_en_only_in_the_en_mode():
    gq = [gold("Q1", "tanglish", ["SOP-A#001"], "SVC-1")]
    fakes = []

    def make(options):
        fakes.append(FakeRetriever({"q Q1": ["SOP-A#001"]}))
        return fakes[-1]

    reports = await evaluate(gq, make, list(MODES))
    assert [r.mode for r in reports] == ["step0", "adopted", "adopted+en"]
    assert fakes[0].calls == [("q Q1", "q Q1", "SVC-1")]
    assert fakes[2].calls == [("q Q1", "en Q1", "SVC-1")]
    assert all(r.recall() == 1.0 for r in reports)
    step0 = MODES["step0"][0]
    assert not (step0.dual or step0.boost or step0.diversity or step0.cabinet_channel)


def test_gold_file_is_valid_and_points_at_real_chunks():
    from kural.ingest.chunkers import chunk_document
    from kural.ingest.run import load_corpus

    rows = load_gold(ROOT / "data/eval/gold_queries.jsonl")
    assert len(rows) == 20
    chunks = {
        c.chunk_id
        for meta, body in load_corpus(ROOT / "data/corpus")[0]
        for c in chunk_document(meta["doc_id"], meta["source_type"], body)
    }
    assert {c for r in rows for c in r.gold_chunk_ids} <= chunks
    assert sum(1 for r in rows if not r.gold_chunk_ids) == 2  # S10-style
    assert sum(1 for r in rows if r.service_id) == 10


def test_load_gold_rejects_duplicates(tmp_path):
    line = json.dumps(gold("Q1", "en", []).model_dump())
    path = tmp_path / "g.jsonl"
    path.write_text(line + "\n" + line + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="duplicate"):
        load_gold(path)
