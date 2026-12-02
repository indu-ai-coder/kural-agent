"""Create the single-field vector index on kb_chunks.embedding (flat, dimension EMBEDDING_DIM).

    uv run python scripts/create_vector_index.py            # create unless it already exists
    uv run python scripts/create_vector_index.py --print    # only show the gcloud command

COSINE is chosen per query (find_nearest), not on the index. No other fields are indexed:
filtering happens in Python after KNN (contracts/data-models.md §1). Index builds take a few
minutes (the command returns at once with --async); `gcloud firestore indexes composite list`
shows the state.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess

from kural.shared.config import get_settings

COLLECTION, FIELD = "kb_chunks", "embedding"


def create_command(project: str, database: str, dim: int) -> list[str]:
    """gcloud command that creates the vector index."""
    vector = json.dumps({"dimension": str(dim), "flat": "{}"}, separators=(",", ":"))
    return [
        "gcloud", "firestore", "indexes", "composite", "create",
        f"--project={project}", f"--database={database}",
        f"--collection-group={COLLECTION}", "--query-scope=COLLECTION",
        f"--field-config=field-path={FIELD},vector-config={vector}", "--async",
    ]  # fmt: skip


def existing_vector_index(project: str, database: str, dim: int) -> str | None:
    """Name and state of an existing matching vector index, or None."""
    out = subprocess.run(
        [shutil.which("gcloud") or "gcloud", "firestore", "indexes", "composite", "list",
         f"--project={project}", f"--database={database}", "--format=json"],
        capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    for index in json.loads(out or "[]"):
        if not index.get("name", "").split("/collectionGroups/")[-1].startswith(COLLECTION):
            continue
        for f in index.get("fields", []):
            vc = f.get("vectorConfig") or {}
            if f.get("fieldPath") == FIELD and int(vc.get("dimension", 0)) == dim:
                return f"{index['name'].rsplit('/', 1)[-1]} ({index.get('state')})"
    return None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--print", action="store_true", help="print the command, don't run it")
    args = p.parse_args()
    s = get_settings()
    cmd = create_command(s.google_cloud_project, s.firestore_database, s.embedding_dim)
    print(" ".join(cmd))
    if args.print:
        return
    found = existing_vector_index(s.google_cloud_project, s.firestore_database, s.embedding_dim)
    if found:
        print(f"vector index already exists: {found}")
        return
    cmd[0] = shutil.which("gcloud") or "gcloud"
    subprocess.run(cmd, check=True)


if __name__ == "__main__":
    main()
