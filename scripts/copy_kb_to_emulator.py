"""Copy the knowledge base (kb_docs, kb_chunks with vectors) from the real project database
into the local Firestore emulator, for the voice eval. Reads the real database, never writes it.

    uv run python scripts/copy_kb_to_emulator.py --emulator localhost:8085

GOOGLE_CLOUD_PROJECT / FIRESTORE_DATABASE come from Settings; FIRESTORE_EMULATOR_HOST must NOT
be set in the environment (the source must be the real database).
"""

from __future__ import annotations

import argparse
import os

from google.cloud import firestore

from kural.shared.config import get_settings

COLLECTIONS = ("kb_docs", "kb_chunks")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--emulator", required=True, help="host:port of the Firestore emulator")
    args = p.parse_args()
    settings = get_settings()
    if os.environ.get("FIRESTORE_EMULATOR_HOST") or settings.firestore_emulator_host:
        raise SystemExit("unset FIRESTORE_EMULATOR_HOST: the source must be the real database")
    project, database = settings.google_cloud_project, settings.firestore_database
    source = firestore.Client(project=project, database=database)  # real, read-only use
    os.environ["FIRESTORE_EMULATOR_HOST"] = args.emulator
    target = firestore.Client(project=project, database=database)  # emulator
    for name in COLLECTIONS:
        n = 0
        batch = target.batch()
        for doc in source.collection(name).stream():
            batch.set(target.collection(name).document(doc.id), doc.to_dict())
            n += 1
            if n % 200 == 0:
                batch.commit()
                batch = target.batch()
        batch.commit()
        print(f"{name}: {n} docs copied to the emulator at {args.emulator}")


if __name__ == "__main__":
    main()
