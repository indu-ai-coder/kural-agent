"""Reusable adapter contract suite (contracts/data-models.md §3).

Every implementation of an interface must pass the same tests. A backend's test module
subclasses these classes (named Test…) and provides the fixtures `sr_adapter`, `stock_adapter`
and/or `netops_adapter` for a freshly seeded backend (data/seed). The Sheets adapters (T19) reuse
the first two classes unchanged.
"""

from __future__ import annotations

import uuid

import pytest

from kural.relay.adapters.base import (
    AdapterError,
    NetworkOpsAdapter,
    ServiceRequestAdapter,
    StockAdapter,
)
from kural.shared.models import RemoteActionCreate, RemoteParams, ServiceRequestCreate

ACTOR = "user-contract0001"


def new_key() -> str:
    return f"ca_{uuid.uuid4().hex[:12]}"


def sr_request(**overrides) -> ServiceRequestCreate:
    fields = {
        "service_id": "SVC-88107",
        "team": "fibre",
        "priority": "P1",
        "summary_en": "Splitter fault at CAB-C14",
        "created_by": ACTOR,
    } | overrides
    return ServiceRequestCreate(**fields)


class ServiceRequestAdapterContract:
    """Behaviour every ServiceRequestAdapter must have."""

    async def test_is_a_service_request_adapter(self, sr_adapter):
        assert isinstance(sr_adapter, ServiceRequestAdapter)
        assert sr_adapter.backend in ("mock", "sheets")

    async def test_create_returns_id_and_url(self, sr_adapter):
        sr = await sr_adapter.create(sr_request(), new_key())
        assert sr.sr_id.startswith("SR-") and sr.url and sr.status == "open"
        assert (sr.service_id, sr.team, sr.priority) == ("SVC-88107", "fibre", "P1")

    async def test_same_idempotency_key_returns_same_sr(self, sr_adapter):
        key = new_key()
        first = await sr_adapter.create(sr_request(), key)
        again = await sr_adapter.create(sr_request(), key)
        assert again.sr_id == first.sr_id
        other = await sr_adapter.create(sr_request(), new_key())
        assert other.sr_id != first.sr_id

    async def test_unknown_service_is_a_validation_error(self, sr_adapter):
        with pytest.raises(AdapterError) as err:
            await sr_adapter.create(sr_request(service_id="SVC-99999"), new_key())
        assert err.value.code == "validation"

    async def test_needs_service_or_cabinet(self, sr_adapter):
        # bypass the model's own check: the backend must refuse it too
        req = ServiceRequestCreate.model_construct(
            **sr_request().model_dump() | {"service_id": None, "cabinet_id": None}
        )
        with pytest.raises(AdapterError) as err:
            await sr_adapter.create(req, new_key())
        assert err.value.code == "validation"

    async def test_list_open_by_service_and_by_cabinet(self, sr_adapter):
        sr = await sr_adapter.create(sr_request(), new_key())
        by_service = await sr_adapter.list_open(service_id="SVC-88107")
        by_cabinet = await sr_adapter.list_open(cabinet_id="CAB-C14")
        assert sr.sr_id in {s.sr_id for s in by_service}
        assert sr.sr_id in {s.sr_id for s in by_cabinet}
        assert all(s.status == "open" for s in by_service + by_cabinet)
        assert sr.sr_id not in {s.sr_id for s in await sr_adapter.list_open(cabinet_id="CAB-C11")}


class StockAdapterContract:
    """Behaviour every StockAdapter must have."""

    async def test_is_a_stock_adapter(self, stock_adapter):
        assert isinstance(stock_adapter, StockAdapter)

    async def test_lookup_patch_cord(self, stock_adapter):
        items = await stock_adapter.lookup("patch cord")
        assert any(i.part_no == "PATCH-SCAPC-3M" for i in items)
        assert len(items) <= 5

    async def test_service_type_filter(self, stock_adapter):
        assert await stock_adapter.lookup("patch cord", service_type="dth") == []
        dth = await stock_adapter.lookup("LNB", service_type="dth")
        assert dth and all("dth" in i.compatible_service_types for i in dth)

    async def test_out_of_stock_rows_come_with_lead_time(self, stock_adapter):
        items = await stock_adapter.lookup("STB-HD", service_type="dth")
        empty = [i for i in items if i.qty == 0]
        assert empty and empty[0].location == "VAN-11" and empty[0].lead_time_days >= 1
        assert any(i.qty > 0 and i.location == "STORE-CHS" for i in items)


class NetworkOpsAdapterContract:
    """Behaviour every NetworkOpsAdapter must have (mock only for now; USP later)."""

    async def test_is_a_network_ops_adapter(self, netops_adapter):
        assert isinstance(netops_adapter, NetworkOpsAdapter)

    async def test_get_service(self, netops_adapter):
        svc = await netops_adapter.get_service("SVC-88107")
        assert (svc.service_type, svc.cabinet_id, svc.open_requests) == ("ftth", "CAB-C14", 0)

    async def test_unknown_service_is_not_found(self, netops_adapter):
        with pytest.raises(AdapterError) as err:
            await netops_adapter.get_service("SVC-99999")
        assert err.value.code == "not_found"
        with pytest.raises(AdapterError) as err:
            await netops_adapter.diagnose("SVC-99999")
        assert err.value.code == "not_found"

    async def test_diagnose_returns_flags(self, netops_adapter):
        line = await netops_adapter.diagnose("SVC-88107", "line")
        assert line.line.flag == "los" and line.summary_en
        wifi = await netops_adapter.diagnose("SVC-88112", "wifi")
        assert wifi.wifi.flag == "congested"

    async def test_execute_is_idempotent_and_changes_diagnostics(self, netops_adapter):
        req = RemoteActionCreate(
            action="change_wifi_channel",
            params=RemoteParams(band="5", channel=36),
            reason_en="channel 6 congested",
            created_by=ACTOR,
        )
        key = new_key()
        first = await netops_adapter.execute("SVC-88112", req, key)
        again = await netops_adapter.execute("SVC-88112", req, key)
        assert first.action_id == again.action_id and first.status == "done"
        assert first.service_id == "SVC-88112"
        assert (await netops_adapter.diagnose("SVC-88112", "wifi")).wifi.flag == "ok"

    async def test_wrong_action_for_service_type_is_validation(self, netops_adapter):
        req = RemoteActionCreate(action="reboot_ont", reason_en="test", created_by=ACTOR)
        with pytest.raises(AdapterError) as err:
            await netops_adapter.execute("SVC-88124", req, new_key())  # DTH service
        assert err.value.code == "validation"
