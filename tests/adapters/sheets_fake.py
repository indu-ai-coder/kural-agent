"""In-memory stand-in for SheetsClient: same async methods, a dict of tabs of rows."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from kural.relay.adapters.base import AdapterError
from kural.relay.adapters.sheets_service_requests import COLUMNS
from kural.shared.models import ServiceInfo

SEED = Path(__file__).resolve().parents[2] / "data" / "seed"
_CELL = re.compile(r"^([A-Z]+)(\d+)")


def _col(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + ord(ch) - 64
    return n - 1


class FakeSheetsClient:
    """Rows are lists of strings, row 1 = headers; behaves like the API for what we use."""

    url = "https://docs.google.com/spreadsheets/d/FAKE/edit"

    def __init__(self) -> None:
        self.tabs: dict[str, list[list[str]]] = {"ServiceRequests": [list(COLUMNS)]}
        self.gids = {"ServiceRequests": 101}
        self.appends = 0

    def _split(self, a1: str) -> tuple[list[list[str]], int, int]:
        tab, cells = a1.split("!", 1)
        m = _CELL.match(cells)
        assert m, a1
        return self.tabs[tab], _col(m.group(1)), int(m.group(2))

    async def get_values(self, a1_range: str) -> list[list[str]]:
        rows, _, start = self._split(a1_range)
        out = [list(r) for r in rows[start - 1 :]]
        while out and not any(out[-1]):
            out.pop()
        return out

    async def append_rows(self, a1_range: str, rows: list[list[Any]]) -> int:
        table, _, _ = self._split(a1_range)
        first = len(table) + 1
        table.extend([str(v) for v in r] for r in rows)
        self.appends += 1
        return first

    async def update_values(self, a1_range: str, rows: list[list[Any]]) -> None:
        table, col, row = self._split(a1_range)
        for i, values in enumerate(rows):
            target = table[row - 1 + i]
            target.extend([""] * (col + len(values) - len(target)))
            target[col : col + len(values)] = [str(v) for v in values]

    async def sheet_ids(self) -> dict[str, int]:
        return dict(self.gids)


def seed_services() -> dict[str, dict]:
    rows = json.loads((SEED / "services.json").read_text(encoding="utf-8"))
    return {r["service_id"]: r for r in rows}


async def seed_lookup(service_id: str) -> ServiceInfo:
    """Service directory from data/seed (what the NetworkOpsAdapter returns in the relay)."""
    svc = seed_services().get(service_id)
    if svc is None:
        raise AdapterError("not_found", f"service {service_id}")
    fields = {k: svc[k] for k in ServiceInfo.model_fields if k in svc}
    return ServiceInfo.model_validate(fields | {"open_requests": 0})
