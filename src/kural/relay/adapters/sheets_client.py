"""Thin async wrapper over the Google Sheets v4 API (contracts/data-models.md §3).

Auth is ADC only (`google.auth.default` with the spreadsheets scope): the relay's service
account on Cloud Run, your user ADC locally. No API keys, no key files. Each call runs the
blocking `google-api-python-client` request in `asyncio.to_thread` on its own `httplib2.Http`
(httplib2 is not thread-safe) with a timeout: ADAPTER_TIMEOUT_S for reads,
ADAPTER_WRITE_TIMEOUT_S for writes.

Retries: one retry on 429 or 5xx for calls that are safe to repeat (reads, `update`, `clear`).
An append is not idempotent at this level, so it is retried only on 429 (the request was
refused, nothing written); a 5xx or timeout on an append raises `AdapterError(uncertain=True)`
and the caller (the SR adapter, via the guard's retry with the same idempotency key) looks the
key up before appending again.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from typing import Any

from kural.relay.adapters.base import AdapterError, AdapterErrorCode

SCOPES = ("https://www.googleapis.com/auth/spreadsheets",)
RETRY_STATUSES = frozenset({429, 500, 502, 503, 504})
_ROW = re.compile(r"![A-Z]+(\d+)")


def _code_for(status: int) -> AdapterErrorCode:
    if status == 404:
        return "not_found"
    if status == 400:
        return "validation"
    return "unavailable"


def first_row(updated_range: str) -> int:
    """Row number from an A1 range such as `ServiceRequests!A7:O7`."""
    match = _ROW.search(updated_range)
    if not match:
        raise AdapterError("unavailable", f"unexpected range {updated_range!r}", uncertain=True)
    return int(match.group(1))


class SheetsClient:
    """Async Sheets v4 calls for one spreadsheet."""

    def __init__(
        self,
        spreadsheet_id: str,
        timeout_s: float = 3.0,
        write_timeout_s: float = 5.0,
        credentials: Any = None,
    ) -> None:
        if not spreadsheet_id:
            raise ValueError("SHEETS_SPREADSHEET_ID is not set")
        self.spreadsheet_id = spreadsheet_id
        self.timeout_s = timeout_s
        self.write_timeout_s = write_timeout_s
        self._credentials = credentials
        self._service: Any = None
        self._lock = asyncio.Lock()

    @property
    def url(self) -> str:
        """Browser URL of the spreadsheet."""
        return f"https://docs.google.com/spreadsheets/d/{self.spreadsheet_id}/edit"

    async def _api(self) -> Any:
        async with self._lock:
            if self._service is None:
                self._service = await asyncio.to_thread(self._build)
            return self._service

    def _build(self) -> Any:
        import google.auth
        from googleapiclient.discovery import build

        if self._credentials is None:
            self._credentials, _ = google.auth.default(scopes=list(SCOPES))
        return build("sheets", "v4", credentials=self._credentials, cache_discovery=False)

    def _execute(self, request: Any, timeout_s: float) -> Any:
        import google_auth_httplib2
        import httplib2

        http = google_auth_httplib2.AuthorizedHttp(
            self._credentials, http=httplib2.Http(timeout=timeout_s)
        )
        return request.execute(http=http, num_retries=0)

    async def _call(
        self, make: Callable[[Any], Any], *, write: bool = False, retry_5xx: bool = True
    ) -> Any:
        """Run one API request off the event loop; map errors; retry once when allowed."""
        from googleapiclient.errors import HttpError

        values = (await self._api()).spreadsheets()
        timeout = self.write_timeout_s if write else self.timeout_s
        for attempt in (1, 2):
            try:
                return await asyncio.wait_for(
                    asyncio.to_thread(self._execute, make(values), timeout), timeout + 1
                )
            except HttpError as exc:
                status = int(exc.resp.status)
                retryable = status == 429 or (retry_5xx and status in RETRY_STATUSES)
                if attempt == 1 and retryable:
                    continue
                raise AdapterError(
                    _code_for(status), f"sheets {status}", uncertain=write and status >= 500
                ) from exc
            except (TimeoutError, OSError) as exc:  # socket timeouts, connection errors
                if attempt == 1 and retry_5xx:
                    continue
                raise AdapterError(
                    "unavailable", f"sheets {type(exc).__name__}", uncertain=write
                ) from exc
        raise AssertionError("unreachable")

    async def get_values(self, a1_range: str) -> list[list[str]]:
        """Cell values (formatted strings) of a range; trailing empty cells are dropped."""
        sid = self.spreadsheet_id
        data = await self._call(lambda s: s.values().get(spreadsheetId=sid, range=a1_range))
        return data.get("values", [])

    async def append_rows(self, a1_range: str, rows: list[list[Any]]) -> int:
        """Append rows (RAW, never parsed as formulas); return the first new row number."""
        sid = self.spreadsheet_id
        data = await self._call(
            lambda s: s.values().append(
                spreadsheetId=sid,
                range=a1_range,
                valueInputOption="RAW",
                insertDataOption="INSERT_ROWS",
                body={"values": rows},
            ),
            write=True,
            retry_5xx=False,
        )
        return first_row(data["updates"]["updatedRange"])

    async def update_values(self, a1_range: str, rows: list[list[Any]]) -> None:
        """Overwrite a range (RAW)."""
        sid = self.spreadsheet_id
        await self._call(
            lambda s: s.values().update(
                spreadsheetId=sid, range=a1_range, valueInputOption="RAW", body={"values": rows}
            ),
            write=True,
        )

    async def clear(self, a1_range: str) -> None:
        """Clear the values of a range (formatting stays)."""
        sid = self.spreadsheet_id
        await self._call(
            lambda s: s.values().clear(spreadsheetId=sid, range=a1_range, body={}), write=True
        )

    async def sheet_ids(self) -> dict[str, int]:
        """Tab title → gid."""
        sid = self.spreadsheet_id
        data = await self._call(lambda s: s.get(spreadsheetId=sid, fields="sheets.properties"))
        return {
            sh["properties"]["title"]: int(sh["properties"]["sheetId"])
            for sh in data.get("sheets", [])
        }

    async def add_sheets(self, titles: list[str]) -> None:
        """Create tabs (caller checks they are missing)."""
        sid = self.spreadsheet_id
        body = {"requests": [{"addSheet": {"properties": {"title": t}}} for t in titles]}
        await self._call(
            lambda s: s.batchUpdate(spreadsheetId=sid, body=body), write=True, retry_5xx=False
        )
