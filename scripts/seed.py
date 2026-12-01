"""Seed Firestore with data/seed/*.json for ops-mock.

    # local emulator (PowerShell)
    $env:FIRESTORE_EMULATOR_HOST="localhost:8085"; uv run python scripts/seed.py --reset
    # the real project database (GOOGLE_CLOUD_PROJECT / FIRESTORE_DATABASE from .env)
    uv run python scripts/seed.py --reset --yes

--reset also clears service requests, remote actions, idempotency keys and ID counters, so the
demo starts again from SR-20001 and RA-0001. Writing to a real database (no emulator) needs --yes.
"""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path

from kural.ops_mock.seed import SEED_DIR, seed_firestore
from kural.shared.config import get_settings
from kural.shared.firestore import get_db


def main() -> None:
    p = argparse.ArgumentParser(description="Load data/seed/*.json into Firestore")
    p.add_argument("--seed-dir", type=Path, default=SEED_DIR)
    p.add_argument("--reset", action="store_true", help="also clear SRs, actions, counters")
    p.add_argument("--yes", action="store_true", help="confirm writing to a real database")
    args = p.parse_args()
    settings = get_settings()
    target = (
        f"emulator {settings.firestore_emulator_host}"
        if settings.firestore_emulator_host
        else f"REAL Firestore {settings.google_cloud_project}/{settings.firestore_database}"
    )
    if not settings.firestore_emulator_host and not args.yes:
        raise SystemExit(f"Refusing to write to {target} without --yes")
    print(f"seeding {target} from {args.seed_dir} (reset={args.reset})")
    counts = asyncio.run(seed_firestore(get_db(), args.seed_dir, args.reset))
    for name, n in counts.items():
        print(f"  {name}: {n}")


if __name__ == "__main__":
    main()
