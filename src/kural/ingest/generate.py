"""Corpus and seed generator CLI.

    uv run python -m kural.ingest.generate --spec data/spec/scenarios.yaml --seed

`--seed` writes data/seed/{services,line_state,van_stock,diag_rules}.json deterministically
(T04a, no LLM). Corpus generation with GENERATOR_MODEL_ID is T04b and is not part of this
module yet, so running without `--seed` exits with a clear message.
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path

from kural.ingest.seed_data import build_all

DEFAULT_SPEC = Path("data/spec/scenarios.yaml")
DEFAULT_SEED_OUT = Path("data/seed")


def write_seed(spec: Path, out_dir: Path) -> dict[str, Path]:
    """Build the seed from `spec` and write one pretty JSON file per collection."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = {}
    for name, data in build_all(spec).items():
        path = out_dir / f"{name}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        written[name] = path
    return written


def seed_report(seed_dir: Path) -> str:
    """One-paragraph summary of the seed files (printed after writing)."""
    services = json.loads((seed_dir / "services.json").read_text(encoding="utf-8"))
    states = json.loads((seed_dir / "line_state.json").read_text(encoding="utf-8"))
    stock = json.loads((seed_dir / "van_stock.json").read_text(encoding="utf-8"))
    types = Counter(s["service_type"] for s in services)
    cabinets = Counter(s["cabinet_id"] for s in services if s["cabinet_id"])
    ont = Counter(s["ont_status"] for s in states if s["ont_status"])
    empty = sum(1 for r in stock if r["qty"] == 0)
    return (
        f"services={len(services)} ({dict(types)}), cabinets={dict(sorted(cabinets.items()))}\n"
        f"line_state={len(states)} ont_status={dict(ont)}, "
        f"after-hints={sum(1 for s in states if s.get('after'))}\n"
        f"van_stock={len(stock)} rows ({empty} at qty 0) across "
        f"{len({r['location'] for r in stock})} locations"
    )


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Generate seed data (and, from T04b, the corpus)")
    p.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    p.add_argument("--seed", action="store_true", help="write data/seed/*.json")
    p.add_argument("--seed-out", type=Path, default=DEFAULT_SEED_OUT)
    p.add_argument("--out", type=Path, help="corpus output folder (T04b)")
    args = p.parse_args(argv)
    if not args.seed:
        raise SystemExit("Corpus generation is task T04b and isn't built yet; use --seed.")
    written = write_seed(args.spec, args.seed_out)
    print("wrote " + ", ".join(str(p) for p in written.values()))
    print(seed_report(args.seed_out))


if __name__ == "__main__":
    main()
