"""ServiceRequestAdapter on Google Sheets (contracts/data-models.md §3, decision 62).

Tab `ServiceRequests`, one SR per row, columns A..O in `COLUMNS` order, row 1 = headers.

- **SR IDs:** `SR-<20000 + n>`, n = data-row number (sheet row 2 → SR-20001), so the ID says
  which row to look at and continues the mock's numbering. `--reset` in scripts/sheets_setup.py
  clears the data rows, so a demo take starts again at SR-20001.
- **Idempotency:** the `idempotency_key` column (the guard's confirmation_id) is looked up
  before appending; a hit returns that row's SR. An append that times out or gets a 5xx is
  reported as uncertain, and the guard's retry with the same key finds the row if it landed.
- **Deep link:** `url` = `<sheet>/edit#gid=<tab gid>&range=A<row>` opens the row.
- **Target check:** the service must exist (looked up through the NetworkOpsAdapter, the
  service directory); a cabinet-only SR is checked by the guard. The service's cabinet is
  stored with the SR so `list_open(cabinet_id=…)` finds it (decision 49 duplicate rule).

Known limitation (single-user demo): two relay instances creating SRs at the same moment could
race on the row number; the row is then re-labelled with its real row's ID and URL. Within one
instance creates are serialised by a lock.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Literal

from kural.relay.adapters.base import AdapterError
from kural.relay.adapters.sheets_client import SheetsClient
from kural.shared.models import (
    PartQty,
    ServiceInfo,
    ServiceRequest,
    ServiceRequestCreate,
    ServiceRequestSummary,
)

COLUMNS = (
    "sr_id", "created_at", "service_id", "cabinet_id", "team", "priority", "status",
    "summary_en", "summary_user_lang", "parts", "citations", "created_by", "source",
    "idempotency_key", "url",
)  # fmt: skip
SR_BASE = 20000
LAST_COL = "O"
_PART = re.compile(r"^\s*(\S+)\s+x(\d+)\s*$")

ServiceLookup = Callable[[str], Awaitable[ServiceInfo]]


def tab_of(a1_range: str) -> str:
    """`ServiceRequests!A1:O` → `ServiceRequests`."""
    return a1_range.split("!", 1)[0].strip("'")


def sr_id_for_row(row: int) -> str:
    """Sheet row 2 (first data row) → SR-20001."""
    return f"SR-{SR_BASE + row - 1}"


def format_parts(parts: list[PartQty]) -> str:
    """Readable cell text: `PATCH-SCAPC-3M x1; LNB-UNIV x2`."""
    return "; ".join(f"{p.part_no} x{p.qty}" for p in parts)


def parse_parts(cell: str) -> list[PartQty]:
    """Inverse of format_parts; ignores pieces typed by hand that do not fit."""
    out = []
    for piece in filter(None, (cell or "").split(";")):
        if m := _PART.match(piece):
            out.append(PartQty(part_no=m.group(1), qty=int(m.group(2))))
    return out


def _record(row: list[str]) -> dict[str, str]:
    padded = list(row) + [""] * (len(COLUMNS) - len(row))
    return dict(zip(COLUMNS, padded, strict=False))


def _to_sr(rec: dict[str, str]) -> ServiceRequest:
    return ServiceRequest.model_construct(
        sr_id=rec["sr_id"],
        created_at=datetime.fromisoformat(rec["created_at"]),
        service_id=rec["service_id"] or None,
        cabinet_id=rec["cabinet_id"] or None,
        team=rec["team"],
        priority=rec["priority"],
        status=rec["status"],
        summary_en=rec["summary_en"],
        summary_user_lang=rec["summary_user_lang"] or None,
        parts=parse_parts(rec["parts"]),
        citations=[c.strip() for c in rec["citations"].split(",") if c.strip()],
        created_by=rec["created_by"],
        source=rec["source"] or "kural-voice",
        url=rec["url"],
    )


class SheetsServiceRequestAdapter:
    """Service requests as rows of the `ServiceRequests` tab."""

    backend: Literal["sheets"] = "sheets"

    def __init__(self, client: SheetsClient, sr_range: str, get_service: ServiceLookup) -> None:
        self.client = client
        self.tab = tab_of(sr_range)
        self.get_service = get_service
        self._gid: int | None = None
        self._lock = asyncio.Lock()

    async def _rows(self, *, for_write: bool = False) -> list[dict[str, str]]:
        try:
            rows = await self.client.get_values(f"{self.tab}!A2:{LAST_COL}")
        except AdapterError as err:
            # during a create, a failed lookup leaves the key's outcome unknown (decision 45)
            err.uncertain = err.uncertain or (for_write and err.code == "unavailable")
            raise
        return [_record(r) for r in rows]

    async def _row_url(self, row: int) -> str:
        if self._gid is None:
            gids = await self.client.sheet_ids()
            if self.tab not in gids:
                raise AdapterError("unavailable", f"tab {self.tab} missing: run sheets_setup.py")
            self._gid = gids[self.tab]
        return f"{self.client.url}#gid={self._gid}&range=A{row}"

    async def _cabinet_for(self, req: ServiceRequestCreate) -> str | None:
        """Validate the target; return the cabinet to store (the service's, if not given)."""
        if not (req.service_id or req.cabinet_id):
            raise AdapterError("validation", "service_id or cabinet_id is required")
        if not req.service_id:
            return req.cabinet_id
        try:
            svc = await self.get_service(req.service_id)
        except AdapterError as err:
            if err.code == "not_found":
                raise AdapterError("validation", f"unknown service {req.service_id}") from err
            raise
        if req.cabinet_id and svc.cabinet_id and req.cabinet_id != svc.cabinet_id:
            where = f"{req.service_id} is on {svc.cabinet_id}, not {req.cabinet_id}"
            raise AdapterError("validation", where)
        return req.cabinet_id or svc.cabinet_id

    async def create(self, req: ServiceRequestCreate, idempotency_key: str) -> ServiceRequest:
        """Append an SR row; the same idempotency key returns the existing row's SR."""
        cabinet_id = await self._cabinet_for(req)
        async with self._lock:
            rows = await self._rows(for_write=True)
            for rec in rows:
                if rec["idempotency_key"] == idempotency_key:
                    return _to_sr(rec)
            expected = len(rows) + 2
            sr = ServiceRequest(
                **req.model_dump(exclude={"cabinet_id"}),
                cabinet_id=cabinet_id,
                sr_id=sr_id_for_row(expected),
                status="open",
                created_at=datetime.now(UTC),
                url=await self._row_url(expected),
            )
            row = await self.client.append_rows(
                f"{self.tab}!A1", [self._cells(sr, idempotency_key)]
            )
            if row != expected:  # a concurrent append took our row: relabel with the real one
                sr = sr.model_copy(
                    update={"sr_id": sr_id_for_row(row), "url": await self._row_url(row)}
                )
                await self.client.update_values(f"{self.tab}!A{row}", [[sr.sr_id]])
                await self.client.update_values(f"{self.tab}!{LAST_COL}{row}", [[sr.url]])
            return sr

    @staticmethod
    def _cells(sr: ServiceRequest, idempotency_key: str) -> list[str]:
        values = {
            **sr.model_dump(mode="json"),
            "service_id": sr.service_id or "",
            "cabinet_id": sr.cabinet_id or "",
            "summary_user_lang": sr.summary_user_lang or "",
            "parts": format_parts(sr.parts),
            "citations": ", ".join(sr.citations),
            "idempotency_key": idempotency_key,
        }
        return [str(values[c]) for c in COLUMNS]

    async def list_open(
        self, service_id: str | None = None, cabinet_id: str | None = None
    ) -> list[ServiceRequestSummary]:
        """Open SRs matching every given filter, oldest first."""
        wanted = {"service_id": service_id, "cabinet_id": cabinet_id, "status": "open"}
        out = [
            ServiceRequestSummary(
                sr_id=r["sr_id"],
                status=r["status"],
                team=r["team"],
                service_id=r["service_id"] or None,
                cabinet_id=r["cabinet_id"] or None,
                summary_en=r["summary_en"],
            )
            for r in await self._rows()
            if r["sr_id"] and all(v is None or r[k] == v for k, v in wanted.items())
        ]
        return sorted(out, key=lambda s: s.sr_id)
