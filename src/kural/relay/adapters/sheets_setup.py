"""Prepare the "Kural Field Ops" sheet: tabs, headers, VanStock seed, demo reset.

Used by scripts/sheets_setup.py. Every step is safe to re-run: missing tabs are added, headers
are rewritten, VanStock is replaced by the seed. `reset_service_requests` clears the SR rows
(headers kept) so a demo take starts again at SR-20001.
"""

from __future__ import annotations

from typing import Any

from kural.relay.adapters.sheets_client import SheetsClient
from kural.relay.adapters.sheets_service_requests import COLUMNS, LAST_COL, tab_of

STOCK_COLUMNS = (
    "part_no", "name", "name_ta", "qty", "location", "compatible_service_types", "lead_time_days",
)  # fmt: skip
STOCK_LAST_COL = "G"


def stock_cells(item: dict[str, Any]) -> list[Any]:
    """One VanStock row; service types as `ftth, dth`."""
    types = item.get("compatible_service_types") or []
    values = {**item, "compatible_service_types": ", ".join(types)}
    return [values.get(c, "") for c in STOCK_COLUMNS]


async def ensure_tabs(client: SheetsClient, sr_range: str, stock_range: str) -> dict[str, int]:
    """Add the ServiceRequests / VanStock tabs if missing and write their headers."""
    sr_tab, stock_tab = tab_of(sr_range), tab_of(stock_range)
    existing = await client.sheet_ids()
    missing = [t for t in (sr_tab, stock_tab) if t not in existing]
    if missing:
        await client.add_sheets(missing)
    await client.update_values(f"{sr_tab}!A1:{LAST_COL}1", [list(COLUMNS)])
    await client.update_values(f"{stock_tab}!A1:{STOCK_LAST_COL}1", [list(STOCK_COLUMNS)])
    return await client.sheet_ids()


async def seed_stock(client: SheetsClient, stock_range: str, items: list[dict[str, Any]]) -> int:
    """Replace the VanStock data rows with the seed; return the row count."""
    tab = tab_of(stock_range)
    await client.clear(f"{tab}!A2:{STOCK_LAST_COL}")
    if items:
        await client.update_values(f"{tab}!A2", [stock_cells(i) for i in items])
    return len(items)


async def reset_service_requests(client: SheetsClient, sr_range: str) -> int:
    """Clear every SR data row (headers stay); return how many there were."""
    tab = tab_of(sr_range)
    rows = await client.get_values(f"{tab}!A2:{LAST_COL}")
    await client.clear(f"{tab}!A2:{LAST_COL}")
    return len(rows)
