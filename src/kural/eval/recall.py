"""Retrieval eval (T07): Recall@5 on data/eval/gold_queries.jsonl, per mode and per slice.

    uv run python -m kural.eval.recall --gold data/eval/gold_queries.jsonl [--repeats 1]

Modes (same corpus, same queries):
- `step0`     single query (query_original), plain KNN: no boost, no cabinet list, no diversity
- `adopted`   the T06 retriever with query_original only (no English rewrite)
- `adopted+en` the T06 retriever with query_en_ref as query_en (what the Live model would send)
Metrics: chunk Recall@5 = |gold ∩ top 5| / |gold| averaged over answerable queries (spec metric),
doc Recall@5 (a gold document counts if any of its chunks is in the top 5), cross-language
recall (gold chunks whose document language differs from the query language), "no result" rate
on unanswerable queries, latency p50/p95. Writes docs/eval-report.md between
<!-- recall:start --> and <!-- recall:end -->.
"""

from __future__ import annotations

import argparse
import asyncio
import re
import statistics
import sys
from dataclasses import dataclass, field, replace
from pathlib import Path

from pydantic import BaseModel, Field

from kural.relay.retriever import Retriever, RetrieverOptions, SearchOutcome

REPORT = Path("docs/eval-report.md")
START, END = "<!-- recall:start -->", "<!-- recall:end -->"
TAMIL_LANGS = {"ta", "tanglish", "mixed"}
MODES: dict[str, tuple[RetrieverOptions, bool]] = {
    "step0": (
        RetrieverOptions(dual=False, boost=False, diversity=False, cabinet_channel=False),
        False,
    ),  # noqa: E501
    "adopted": (RetrieverOptions(), False),
    "adopted+en": (RetrieverOptions(), True),
}


class GoldQuery(BaseModel):
    """One line of gold_queries.jsonl."""

    id: str
    scenario_id: str
    lang: str = Field(pattern=r"^(ta|tanglish|en|mixed)$")
    service_id: str | None = None
    query: str
    query_en_ref: str
    gold_chunk_ids: list[str]
    reviewed_by: str = ""


def load_gold(path: Path) -> list[GoldQuery]:
    """Gold queries; IDs must be unique."""
    rows = [
        GoldQuery.model_validate_json(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    ids = [r.id for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate gold query IDs")
    return rows


@dataclass
class QueryResult:
    """One query in one mode."""

    gold: GoldQuery
    top: list[str]
    timings: dict[str, float]
    top_similarity: float | None

    @property
    def answerable(self) -> bool:
        return bool(self.gold.gold_chunk_ids)

    def chunk_recall(self) -> float:
        g = set(self.gold.gold_chunk_ids)
        return len(g & set(self.top)) / len(g)

    def doc_recall(self) -> float:
        g = {c.split("#")[0] for c in self.gold.gold_chunk_ids}
        return len(g & {c.split("#")[0] for c in self.top}) / len(g)

    def cross_gold(self, doc_lang: dict[str, str]) -> list[str]:
        """Gold chunks in the 'other' language: English docs for Tamil-side queries and back."""
        query_tamil = self.gold.lang in TAMIL_LANGS
        out = []
        for c in self.gold.gold_chunk_ids:
            lang = doc_lang.get(c.split("#")[0], "en")
            if lang == "mixed":
                continue  # neither side
            if (lang == "ta") != query_tamil:
                out.append(c)
        return out


@dataclass
class ModeReport:
    """Aggregates for one mode."""

    mode: str
    results: list[QueryResult] = field(default_factory=list)

    def answerable(self, pred=lambda r: True) -> list[QueryResult]:  # noqa: ANN001
        return [r for r in self.results if r.answerable and pred(r)]

    @staticmethod
    def mean(values: list[float]) -> float | None:
        return round(statistics.fmean(values), 3) if values else None

    def recall(self, pred=lambda r: True, doc: bool = False) -> float | None:  # noqa: ANN001
        rows = self.answerable(pred)
        return self.mean([r.doc_recall() if doc else r.chunk_recall() for r in rows])

    def cross_recall(
        self, doc_lang: dict[str, str], pred=lambda r: True
    ) -> tuple[float | None, int]:  # noqa: ANN001, E501
        hits = total = 0
        for r in self.answerable(pred):
            cross = r.cross_gold(doc_lang)
            total += len(cross)
            hits += len(set(cross) & set(r.top))
        return (round(hits / total, 3) if total else None), total

    def latency(self, key: str = "total_ms") -> tuple[float, float]:
        values = sorted(r.timings[key] for r in self.results)
        p95 = values[min(len(values) - 1, round(0.95 * (len(values) - 1)))]
        return statistics.median(values), p95


async def run_mode(retriever: Retriever, gold: list[GoldQuery], use_en: bool) -> list[QueryResult]:
    """Run every gold query through one retriever configuration."""
    out = []
    for g in gold:
        outcome: SearchOutcome = await retriever.search(
            g.query, g.query_en_ref if use_en else g.query, g.service_id
        )
        top = [item.chunk_id for item in outcome.result.results]
        out.append(QueryResult(g, top, outcome.timings, outcome.top_similarity))
    return out


def fmt(value: float | None) -> str:
    return "–" if value is None else f"{value:.2f}"


def render(reports: list[ModeReport], doc_lang: dict[str, str], gold_path: Path, note: str) -> str:
    """Markdown section for docs/eval-report.md."""
    answerable = reports[0].answerable()
    reviewed = sum(1 for r in reports[0].results if r.gold.reviewed_by.strip())
    lines = [
        START,
        "## Retrieval: Recall@5 (T07)",
        f"_Generated by `kural.eval.recall` from `{gold_path.as_posix()}`: "
        f"{len(reports[0].results)} queries ({len(answerable)} answerable, "
        f"{len(reports[0].results) - len(answerable)} "
        f"unanswerable), {reviewed} human-reviewed. {note}_",
        "",
        "| Slice | n | "
        + " | ".join(f"{r.mode} chunk R@5" for r in reports)
        + " | "
        + " | ".join(f"{r.mode} doc R@5" for r in reports)
        + " |",
        "|---|---|" + "---|" * (2 * len(reports)),
    ]
    slices = [
        ("All answerable", lambda r: True),
        ("With service ID", lambda r: bool(r.gold.service_id)),
        ("Without service ID", lambda r: not r.gold.service_id),
        ("Query in Tamil (ta)", lambda r: r.gold.lang == "ta"),
        ("Query in Tanglish", lambda r: r.gold.lang == "tanglish"),
        ("Query code-mixed (mixed)", lambda r: r.gold.lang == "mixed"),
        ("Query in English (en)", lambda r: r.gold.lang == "en"),
    ]
    for name, pred in slices:
        n = len(reports[0].answerable(pred))
        chunk = " | ".join(fmt(r.recall(pred)) for r in reports)
        doc = " | ".join(fmt(r.recall(pred, doc=True)) for r in reports)
        lines.append(f"| {name} | {n} | {chunk} | {doc} |")
    lines += ["", "**Cross-language gold chunks found in the top 5** (Tamil-side query → English "
              "source, English query → Tamil chat; `mixed`-language docs excluded):", "",
              "| Direction | gold chunks | " + " | ".join(r.mode for r in reports) + " |",
              "|---|---|" + "---|" * len(reports)]  # fmt: skip
    for name, pred in (
        ("ta / tanglish / mixed → en", lambda r: r.gold.lang in TAMIL_LANGS),
        ("en → ta", lambda r: r.gold.lang == "en"),
    ):
        vals = [r.cross_recall(doc_lang, pred) for r in reports]
        lines.append(f"| {name} | {vals[0][1]} | " + " | ".join(fmt(v[0]) for v in vals) + " |")
    lines += ["", "**Unanswerable queries (S10-style)** and latency (laptop → us-central1; "
              "Cloud Run will be lower):", "",
              "| Mode | unanswerable with no result | top similarity unanswerable (max) | top-1 "
              "similarity answerable (min) | total ms p50 / p95 | embed p50 | knn p50 |",
              "|---|---|---|---|---|---|---|"]  # fmt: skip
    for r in reports:
        un = [q for q in r.results if not q.answerable]
        empty = sum(1 for q in un if not q.top)
        un_sim = max((q.top_similarity or 0 for q in un), default=None)
        ans_sim = min((q.top_similarity or 0 for q in r.answerable()), default=None)
        p50, p95 = r.latency()
        lines.append(
            f"| {r.mode} | {empty}/{len(un)} | {fmt(un_sim)} | {fmt(ans_sim)} | "
            f"{p50:.0f} / {p95:.0f} | {r.latency('embed_ms')[0]:.0f} | {r.latency('knn_ms')[0]:.0f} |"  # noqa: E501
        )
    final = reports[-1]
    misses = [q for q in final.answerable() if q.chunk_recall() < 1]
    lines += ["", f"**Misses in `{final.mode}`** (gold chunks not in the top 5):", ""]
    for q in misses:
        missing = [c for c in q.gold.gold_chunk_ids if c not in q.top]
        lines.append(f"- {q.gold.id} ({q.gold.lang}, {q.gold.service_id or 'no service'}): "
                     f"missing {', '.join(missing)}; got {', '.join(q.top)}")  # fmt: skip
    if not misses:
        lines.append("- none")
    lines.append(END)
    return "\n".join(lines) + "\n"


def write_section(report_path: Path, section: str) -> None:
    """Replace the text between the markers (append the section if they are missing)."""
    text = report_path.read_text(encoding="utf-8") if report_path.is_file() else ""
    pattern = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.DOTALL)
    if pattern.search(text):
        text = pattern.sub(lambda _: section, text, count=1)
    else:
        text = text.rstrip("\n") + "\n\n" + section
    report_path.write_text(text, encoding="utf-8", newline="\n")


async def evaluate(gold: list[GoldQuery], make: callable, modes: list[str]) -> list[ModeReport]:  # noqa: ANN001
    """Run each mode; `make(options)` builds a Retriever (fakes in tests)."""
    reports = []
    for mode in modes:
        options, use_en = MODES[mode]
        reports.append(ModeReport(mode, await run_mode(make(options), gold, use_en)))
    return reports


def doc_languages(corpus: Path) -> dict[str, str]:
    """doc_id -> front-matter lang."""
    from kural.ingest.run import load_corpus

    return {meta["doc_id"]: meta["lang"] for meta, _ in load_corpus(corpus)[0]}


def main(argv: list[str] | None = None) -> None:
    from kural.relay.embedder import GeminiQueryEmbedder
    from kural.relay.retriever import FirestoreServiceDirectory, FirestoreVectorStore
    from kural.shared.config import get_settings
    from kural.shared.firestore import get_db

    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Recall@5 on the gold queries")
    p.add_argument("--gold", type=Path, default=Path("data/eval/gold_queries.jsonl"))
    p.add_argument("--corpus", type=Path, default=Path("data/corpus"))
    p.add_argument("--modes", nargs="+", default=list(MODES), choices=list(MODES))
    p.add_argument("--report", type=Path, default=REPORT)
    p.add_argument("--no-write", action="store_true", help="print only")
    args = p.parse_args(argv)
    s = get_settings()
    db = get_db()
    store = FirestoreVectorStore(db, timeout_s=s.retrieval_timeout_s)
    services = FirestoreServiceDirectory(db)
    embedder = GeminiQueryEmbedder(
        s.embedding_model_id, s.embedding_dim, s.google_cloud_project, s.google_cloud_location,
        timeout_s=s.retrieval_timeout_s,
    )  # fmt: skip
    base = RetrieverOptions(top_k=s.retrieval_top_k, min_score=s.retrieval_min_score)

    def make(options: RetrieverOptions) -> Retriever:
        switches = {
            k: getattr(options, k) for k in ("dual", "boost", "diversity", "cabinet_channel")
        }
        return Retriever(embedder, store, services, replace(base, **switches))

    gold = load_gold(args.gold)

    async def run() -> list[ModeReport]:  # one event loop: the clients are bound to it
        await make(base).search("warm-up", "warm-up", "SVC-88107")  # open connections first
        return await evaluate(gold, make, args.modes)

    reports = asyncio.run(run())
    note = f"Corpus: {args.corpus.as_posix()} in Firestore; embeddings {s.embedding_model_id}."
    section = render(reports, doc_languages(args.corpus), args.gold, note)
    print(section)
    if not args.no_write:
        write_section(args.report, section)
        print(f"updated {args.report}")


if __name__ == "__main__":
    main()
