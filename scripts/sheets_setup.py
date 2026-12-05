"""Set up the "Kural Field Ops" Google Sheet for SR_BACKEND=sheets (T19).

Creates the ServiceRequests and VanStock tabs if missing, writes headers, seeds VanStock from
data/seed/van_stock.json and prints the sheet URL. Safe to re-run.

    uv run python scripts/sheets_setup.py            # set up (keeps SR rows)
    uv run python scripts/sheets_setup.py --reset    # also clear SR rows: next SR is SR-20001

Needs SHEETS_SPREADSHEET_ID in .env and ADC with the spreadsheets scope (no key files).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

from kural.relay.adapters.factory import sheets_client
from kural.relay.adapters.sheets_setup import ensure_tabs, reset_service_requests, seed_stock
from kural.shared.config import get_settings

ROOT = Path(__file__).resolve().parents[1]
STOCK_SEED = ROOT / "data" / "seed" / "van_stock.json"


async def main(reset: bool) -> None:
    settings = get_settings()
    client = sheets_client(settings)
    gids = await ensure_tabs(client, settings.sheets_sr_range, settings.sheets_stock_range)
    print(f"Tabs: {', '.join(f'{t} (gid {g})' for t, g in gids.items())}")
    items = json.loads(STOCK_SEED.read_text(encoding="utf-8"))
    n = await seed_stock(client, settings.sheets_stock_range, items)
    print(f"VanStock: {n} rows from {STOCK_SEED.relative_to(ROOT)}")
    if reset:
        cleared = await reset_service_requests(client, settings.sheets_sr_range)
        print(f"ServiceRequests: cleared {cleared} rows; the next SR is SR-20001")
    print(f"Sheet: {client.url}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--reset", action="store_true", help="clear all service request rows")
    asyncio.run(main(parser.parse_args().reset))
