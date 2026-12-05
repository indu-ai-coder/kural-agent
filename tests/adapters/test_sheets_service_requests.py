"""Sheets ServiceRequestAdapter: the contract suite on an in-memory fake, and live on the sheet.

Live: `uv run python -m pytest -m live tests/adapters/test_sheets_service_requests.py`
(needs SHEETS_SPREADSHEET_ID and ADC with the spreadsheets scope; run scripts/sheets_setup.py
first). It appends a few rows: clear them with `scripts/sheets_setup.py --reset`.
"""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from kural.relay.adapters.base import AdapterError
from kural.relay.adapters.factory import get_service_request_adapter
from kural.relay.adapters.sheets_client import SheetsClient, first_row
from kural.relay.adapters.sheets_service_requests import (
    SheetsServiceRequestAdapter,
    format_parts,
    parse_parts,
    sr_id_for_row,
)
from kural.relay.adapters.sheets_setup import ensure_tabs
from kural.shared.config import Settings, get_settings
from kural.shared.models import PartQty
from tests.adapters.contract import ServiceRequestAdapterContract, new_key, sr_request
from tests.adapters.sheets_fake import FakeSheetsClient, seed_lookup

RANGE = "ServiceRequests!A1:O"


@pytest.fixture
def fake() -> FakeSheetsClient:
    return FakeSheetsClient()


@pytest.fixture
def sr_adapter(fake: FakeSheetsClient) -> SheetsServiceRequestAdapter:
    return SheetsServiceRequestAdapter(fake, RANGE, seed_lookup)  # type: ignore[arg-type]


class TestSheetsServiceRequestAdapterFake(ServiceRequestAdapterContract):
    pass


async def test_ids_follow_rows_and_link_opens_the_row(sr_adapter, fake) -> None:
    first = await sr_adapter.create(sr_request(), new_key())
    second = await sr_adapter.create(sr_request(cabinet_id="CAB-C14"), new_key())
    assert (first.sr_id, second.sr_id) == ("SR-20001", "SR-20002")
    assert second.url == f"{fake.url}#gid=101&range=A3"
    row = fake.tabs["ServiceRequests"][2]
    assert row[0] == "SR-20002" and row[3] == "CAB-C14" and row[-1] == second.url


async def test_service_cabinet_is_stored_and_mismatch_refused(sr_adapter, fake) -> None:
    sr = await sr_adapter.create(sr_request(), new_key())
    assert sr.cabinet_id == "CAB-C14"
    with pytest.raises(AdapterError) as err:
        await sr_adapter.create(sr_request(cabinet_id="CAB-C11"), new_key())
    assert err.value.code == "validation" and fake.appends == 1


async def test_replay_does_not_append_and_round_trips_fields(sr_adapter, fake) -> None:
    key = new_key()
    req = sr_request(
        parts=[PartQty(part_no="PATCH-SCAPC-3M", qty=2)],
        citations=["SOP-03", "TKT-1042"],
        summary_user_lang="CAB-C14 ஸ்ப்ளிட்டர் பழுது",
    )
    first = await sr_adapter.create(req, key)
    again = await sr_adapter.create(req, key)
    assert fake.appends == 1
    assert again.model_dump() == first.model_dump()


async def test_concurrent_append_elsewhere_relabels_the_row(sr_adapter, fake) -> None:
    real_append = fake.append_rows

    async def someone_else_first(a1, rows):  # another writer lands a row just before ours
        await real_append(a1, [["SR-20001", "x"]])
        return await real_append(a1, rows)

    fake.append_rows = someone_else_first
    sr = await sr_adapter.create(sr_request(), new_key())
    assert sr.sr_id == "SR-20002" and sr.url.endswith("range=A3")
    assert fake.tabs["ServiceRequests"][2][0] == "SR-20002"


async def test_list_open_skips_closed_rows(sr_adapter, fake) -> None:
    sr = await sr_adapter.create(sr_request(), new_key())
    fake.tabs["ServiceRequests"][1][6] = "closed"
    assert sr.sr_id not in {s.sr_id for s in await sr_adapter.list_open(service_id="SVC-88107")}


async def test_lookup_failure_during_create_is_uncertain(sr_adapter, fake) -> None:
    async def down(_a1):
        raise AdapterError("unavailable", "sheets 503")

    fake.get_values = down
    with pytest.raises(AdapterError) as err:
        await sr_adapter.create(sr_request(), new_key())
    assert err.value.uncertain
    with pytest.raises(AdapterError) as err:
        await sr_adapter.list_open(service_id="SVC-88107")
    assert not err.value.uncertain


def test_helpers() -> None:
    assert sr_id_for_row(2) == "SR-20001"
    assert first_row("ServiceRequests!A7:O7") == 7
    parts = [PartQty(part_no="LNB-UNIV", qty=1), PartQty(part_no="PATCH-SCAPC-3M", qty=3)]
    assert parse_parts(format_parts(parts)) == parts
    assert parse_parts("hand typed note") == []


def test_factory_picks_sheets() -> None:
    settings = Settings(_env_file=None, sr_backend="sheets", sheets_spreadsheet_id="abc")
    adapter = get_service_request_adapter(settings)
    assert adapter.backend == "sheets"


# ---------------------------------------------------------------- client retry policy
class _Resp(dict):
    def __init__(self, status: int) -> None:
        super().__init__()
        self.status = status
        self.reason = "x"


def _http_error(status: int):
    from googleapiclient.errors import HttpError

    return HttpError(_Resp(status), b"{}")


def _client_with(outcomes: list) -> tuple[SheetsClient, list]:
    client = SheetsClient("abc", credentials=object())
    client._service = MagicMock()  # request builders only; _execute is replaced
    calls: list = []

    def execute(_request, _timeout):
        calls.append(1)
        result = outcomes.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    client._execute = execute  # type: ignore[method-assign]
    return client, calls


async def test_client_retries_reads_once_on_5xx_and_429() -> None:
    client, calls = _client_with([_http_error(503), {"values": [["a"]]}])
    assert await client.get_values("T!A1") == [["a"]] and len(calls) == 2
    client, calls = _client_with([_http_error(429), _http_error(429)])
    with pytest.raises(AdapterError) as err:
        await client.get_values("T!A1")
    assert len(calls) == 2 and err.value.code == "unavailable" and not err.value.uncertain


async def test_client_append_retries_429_but_not_5xx() -> None:
    ok = {"updates": {"updatedRange": "T!A4:O4"}}
    client, calls = _client_with([_http_error(429), ok])
    assert await client.append_rows("T!A1", [["x"]]) == 4 and len(calls) == 2
    client, calls = _client_with([_http_error(500), ok])
    with pytest.raises(AdapterError) as err:
        await client.append_rows("T!A1", [["x"]])
    assert len(calls) == 1 and err.value.uncertain


async def test_client_timeout_on_append_is_uncertain() -> None:
    client, calls = _client_with([TimeoutError()])
    with pytest.raises(AdapterError) as err:
        await client.append_rows("T!A1", [["x"]])
    assert len(calls) == 1 and err.value.uncertain


# ---------------------------------------------------------------- live, on the real sheet
@pytest.fixture
async def live_sr_adapter() -> SheetsServiceRequestAdapter:
    get_settings.cache_clear()
    settings = get_settings()
    if not settings.sheets_spreadsheet_id:
        pytest.skip("SHEETS_SPREADSHEET_ID not set")
    client = SheetsClient(
        settings.sheets_spreadsheet_id,
        timeout_s=max(settings.adapter_timeout_s, 5.0),  # laptop → Google, not in-region
        write_timeout_s=max(settings.adapter_write_timeout_s, 8.0),
    )
    await ensure_tabs(client, settings.sheets_sr_range, settings.sheets_stock_range)  # idempotent
    return SheetsServiceRequestAdapter(client, settings.sheets_sr_range, seed_lookup)


@pytest.mark.live
class TestSheetsServiceRequestAdapterLive(ServiceRequestAdapterContract):
    @pytest.fixture
    def sr_adapter(self, live_sr_adapter):
        return live_sr_adapter
