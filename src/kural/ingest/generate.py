"""Corpus and seed generator CLI.

    uv run python -m kural.ingest.generate --spec data/spec/scenarios.yaml --out data/corpus
    uv run python -m kural.ingest.generate --only S01,S02 --dry-run
    uv run python -m kural.ingest.generate --skip-valid  # only regenerate missing/failed docs
    uv run python -m kural.ingest.generate --check       # re-validate files after a human edit
    uv run python -m kural.ingest.generate --spec data/spec/scenarios.yaml --seed

Without `--seed`: writes the knowledge corpus with GENERATOR_MODEL_ID (T04b, see corpus_gen.py),
prints a validation report and exits 1 if any document failed validation. Files whose front
matter has a non-empty `reviewed_by` are never overwritten.
`--seed` writes data/seed/{services,line_state,van_stock,diag_rules}.json deterministically
(T04a, no LLM).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

from kural.ingest.seed_data import build_all

DEFAULT_SPEC = Path("data/spec/scenarios.yaml")
DEFAULT_SEED_OUT = Path("data/seed")
DEFAULT_CORPUS_OUT = Path("data/corpus")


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


def run_corpus(args: argparse.Namespace, generate=None) -> int:  # noqa: ANN001
    """Generate the corpus; returns the exit code (1 if any document failed)."""
    from kural.ingest.corpus_gen import gemini_generator, generate_corpus, report
    from kural.shared.config import get_settings

    if generate is None:
        s = get_settings()
        generate = gemini_generator(
            s.generator_model_id, s.google_cloud_project, s.text_model_location
        )
    only = {x.strip() for x in args.only.split(",")} if args.only else None
    results = asyncio.run(
        generate_corpus(
            args.spec, args.out, generate, only, args.dry_run, args.concurrency, args.skip_valid
        )
    )
    print(report(results))
    return 1 if any(r.status == "failed" for r in results) else 0


def check_files(args: argparse.Namespace) -> int:
    """Validate the corpus on disk; exit code 1 if anything failed or is missing."""
    from kural.ingest.corpus_gen import check_corpus, report

    results = check_corpus(args.spec, args.out)
    print(report(results))
    return 1 if any(r.status in ("failed", "missing") for r in results) else 0


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Generate the knowledge corpus or the seed data")
    p.add_argument("--spec", type=Path, default=DEFAULT_SPEC)
    p.add_argument("--seed", action="store_true", help="write data/seed/*.json instead")
    p.add_argument("--seed-out", type=Path, default=DEFAULT_SEED_OUT)
    p.add_argument("--out", type=Path, default=DEFAULT_CORPUS_OUT, help="corpus folder")
    p.add_argument("--only", help="comma-separated scenario IDs, e.g. S01,S02 (no distractors)")
    p.add_argument(
        "--dry-run", action="store_true", help="build prompts only; no model calls, no files"
    )
    p.add_argument("--concurrency", type=int, default=2)
    p.add_argument(
        "--skip-valid", action="store_true", help="keep files on disk that already pass the checks"
    )
    p.add_argument("--check", action="store_true", help="re-validate files on disk; no model calls")
    args = p.parse_args(argv)
    if args.check:
        raise SystemExit(check_files(args))
    if not args.seed:
        raise SystemExit(run_corpus(args))
    written = write_seed(args.spec, args.seed_out)
    print("wrote " + ", ".join(str(p) for p in written.values()))
    print(seed_report(args.seed_out))


if __name__ == "__main__":
    main()
