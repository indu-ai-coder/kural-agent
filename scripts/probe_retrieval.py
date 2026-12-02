"""Measure the retriever step by step on the T06 acceptance queries (real Firestore + embeddings).

    uv run python scripts/probe_retrieval.py [--repeats 3]

Steps are cumulative: 0 = single query, plain KNN; 1 = + dual query with RRF; 2 = + service/
cabinet boost (+1 rank per match); 3 = + source diversity; 3b = cabinet boost of 5 ranks;
4 = the service's cabinet as a third RRF list (adopted default, decision 36).
For each query it reports where the target documents land (rank of their best chunk in the
fused list; ✓ = in the returned top 5) and the median latency. Laptop timings include the
network round trip to us-central1; Cloud Run timings will be lower.
"""

from __future__ import annotations

import argparse
import asyncio
import statistics
import sys
from dataclasses import replace

from kural.relay.embedder import GeminiQueryEmbedder
from kural.relay.retriever import (
    FirestoreServiceDirectory,
    FirestoreVectorStore,
    Retriever,
    RetrieverOptions,
)
from kural.shared.config import get_settings
from kural.shared.firestore import get_db

S01_EN = "FTTH ONT LOS red light customer offline troubleshooting"  # Live model's rewrite (T03)
QUERIES = [
    ("S01-ta", "SVC-88107-ல ONT-ல LOS சிவப்பு லைட் எரியுது, கஸ்டமர் ஆஃப்லைன். என்ன பண்ணணும்?",
     S01_EN, "SVC-88107", ["CHAT-20261118-NOC", "SOP-FTTH-07"]),
    ("S01-tanglish", "SVC-88107, ONT la LOS red light, customer offline. Enna pannanum?",
     S01_EN, "SVC-88107", ["CHAT-20261118-NOC", "SOP-FTTH-07"]),
    ("S01-en", "SVC-88107 has a red LOS light on the ONT and the customer is offline. What should I do?",  # noqa: E501
     S01_EN, "SVC-88107", ["CHAT-20261118-NOC", "SOP-FTTH-07"]),
    ("S07-en", "The mesh node on SVC-88118 shows an amber light and the bedroom is slow. What does amber mean?",  # noqa: E501
     "mesh node amber LED meaning slow Wi-Fi in bedroom", "SVC-88118",
     ["CHAT-20261116-FLD", "MAN-MESH-01"]),
]  # fmt: skip
STEPS = [
    (
        "0 single query, KNN",
        RetrieverOptions(dual=False, boost=False, diversity=False, cabinet_channel=False),
    ),
    (
        "1 + dual query RRF",
        RetrieverOptions(dual=True, boost=False, diversity=False, cabinet_channel=False),
    ),
    (
        "2 + service/cabinet boost",
        RetrieverOptions(dual=True, boost=True, diversity=False, cabinet_channel=False),
    ),
    ("3 + diversity (cap 2/type)", RetrieverOptions(cabinet_channel=False)),
    ("3b cabinet boost 5 ranks", RetrieverOptions(cabinet_boost_ranks=5, cabinet_channel=False)),
    ("4 cabinet as 3rd RRF list (adopted)", RetrieverOptions()),
]


def doc_rank(ranked: list[str], doc_id: str) -> int | None:
    """1-based rank of the first chunk of `doc_id` in a ranking."""
    for i, chunk_id in enumerate(ranked, start=1):
        if chunk_id.split("#")[0] == doc_id:
            return i
    return None


async def main(repeats: int) -> None:
    s = get_settings()
    db = get_db()
    store = FirestoreVectorStore(db, timeout_s=s.retrieval_timeout_s)
    services = FirestoreServiceDirectory(db)
    embedder = GeminiQueryEmbedder(
        s.embedding_model_id,
        s.embedding_dim,
        s.google_cloud_project,
        s.google_cloud_location,
        timeout_s=s.retrieval_timeout_s,
    )
    base = RetrieverOptions(top_k=s.retrieval_top_k, min_score=s.retrieval_min_score)
    warm = Retriever(embedder, store, services, base)
    await warm.search("warm-up", "warm-up", "SVC-88107")  # first calls open connections
    print("| Step | Query | Target ranks (✓ = top 5) | Top 5 | embed / knn / total ms (median) |")
    print("|---|---|---|---|---|")
    for step, opts in STEPS:
        retriever = Retriever(embedder, store, services, replace(base, **_switches(opts)))
        for qid, original, en, service_id, targets in QUERIES:
            runs = [await retriever.search(original, en, service_id) for _ in range(repeats)]
            top = [item.chunk_id for item in runs[-1].result.results]
            marks = []
            for doc in targets:
                in_top = doc_rank(top, doc)
                fused = doc_rank(runs[-1].ranked, doc)
                marks.append(f"{doc.split('-')[0]}:{'✓' if in_top else '✗'}{fused or '–'}")
            t = {k: statistics.median(r.timings[k] for r in runs) for k in runs[0].timings}
            print(
                f"| {step} | {qid} | {' '.join(marks)} | {', '.join(top)} | "
                f"{t['embed_ms']:.0f} / {t['knn_ms']:.0f} / {t['total_ms']:.0f} |",
                flush=True,
            )


def _switches(opts: RetrieverOptions) -> dict:
    keys = ("dual", "boost", "diversity", "cabinet_boost_ranks", "cabinet_channel")
    return {k: getattr(opts, k) for k in keys}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--repeats", type=int, default=3)
    asyncio.run(main(parser.parse_args().repeats))
