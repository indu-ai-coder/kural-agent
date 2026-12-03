"""Set `doc_date` on existing kb_docs / kb_chunks from the corpus (decision 42).

Ingest writes `doc_date` from now on, but its content hash leaves unchanged chunks alone, so
this one-off fills the field in place: no enrichment, no embedding, nothing else touched.

    uv run python scripts/backfill_doc_dates.py --corpus data/corpus            # dry run
    uv run python scripts/backfill_doc_dates.py --corpus data/corpus --apply
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from google.cloud.firestore import FieldFilter

from kural.ingest.dates import doc_date
from kural.ingest.run import load_corpus
from kural.shared.firestore import get_db


async def backfill(corpus: Path, apply: bool) -> None:
    """Print each dated doc and its chunk count; write only with --apply."""
    db = get_db()
    docs, errors = load_corpus(corpus)
    for err in errors:
        print(f"skip: {err}")
    updated = 0
    for meta, body in docs:
        value = doc_date(meta["doc_id"], meta["source_type"], body)
        if value is None:
            continue
        query = db.collection("kb_chunks").where(filter=FieldFilter("doc_id", "==", meta["doc_id"]))
        snaps = await query.select(["doc_id"]).get()
        print(f"{meta['doc_id']:<20} {value}  {len(snaps)} chunks")
        if apply:
            for snap in snaps:
                await snap.reference.update({"doc_date": value})
            await db.collection("kb_docs").document(meta["doc_id"]).update({"doc_date": value})
            updated += len(snaps)
    print(f"{'updated' if apply else 'would update'} chunks: {updated if apply else 'see above'}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--corpus", type=Path, default=Path("data/corpus"))
    p.add_argument("--apply", action="store_true", help="write (default: dry run)")
    args = p.parse_args()
    asyncio.run(backfill(args.corpus, args.apply))


if __name__ == "__main__":
    main()
