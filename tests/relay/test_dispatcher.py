"""T11 dispatcher: contract shapes, citations, errors, timeouts, ID normalisation (fakes)."""

from __future__ import annotations

import asyncio

import pytest

from kural.relay.adapters.base import AdapterError
from kural.relay.dispatcher import INSTRUCTIONS, build_dispatcher
from kural.relay.retriever import SearchOutcome
from kural.relay.tool_handlers.ids import cabinet_id, service_id
from kural.relay.tools import TurnContext
from kural.shared.models import (
    CheckVanStockResult,
    Diagnostics,
    GetOpenRequestsResult,
    GetServiceResult,
    SearchKnowledgeResult,
    SearchResultItem,
    ServiceInfo,
    ServiceRequestSummary,
    StockItem,
)

ITEM = SearchResultItem(
    chunk_id="CHAT-20261118-NOC#001", source_type="chat", title="NOC chat", lang="ta",
    snippet="22:40-க்கு CAB-C14 splitter alarm", safety_critical=False,
)  # fmt: skip
SOP = SearchResultItem(chunk_id="SOP-FTTH-07#001", source_type="sop", title="SOP", lang="en",
                       snippet="Ladder safety first", safety_critical=True)  # fmt: skip


class FakeRetriever:
    def __init__(self, items=None, delay: float = 0.0) -> None:  # noqa: ANN001
        self.items = [ITEM, SOP] if items is None else items
        self.delay = delay
        self.calls: list[tuple] = []

    async def search(self, original, english, service, source_types=None):  # noqa: ANN001
        self.calls.append((original, english, service, source_types))
        await asyncio.sleep(self.delay)
        note = None if self.items else "none relevant"
        timings = {"embed_ms": 40.0, "knn_ms": 60.0, "total_ms": 101.0}
        return SearchOutcome(SearchKnowledgeResult(results=self.items, note=note), timings)


SERVICE = ServiceInfo(
    service_id="SVC-88107",
    service_type="ftth",
    plan="Fibre 100",
    area="Velachery",
    cabinet_id="CAB-C14",
    devices=[],
    open_requests=0,
)


class FakeNetops:
    backend = "mock"

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def get_service(self, sid):  # noqa: ANN001
        self.calls.append(("get_service", sid))
        if sid == "SVC-99999":
            raise AdapterError("not_found", "unknown service SVC-99999")
        if sid == "SVC-00000":
            raise AdapterError("unavailable", "503")
        return SERVICE

    async def diagnose(self, sid, scope="all"):  # noqa: ANN001
        self.calls.append(("diagnose", sid, scope))
        return Diagnostics(
            service_id=sid, checked_at="2026-12-02T10:00:00Z",
            line={"ont_status": "los", "optical_rx_dbm": -31.2, "flag": "los"},
            summary_en="No optical signal at the ONT (-31.2 dBm)",
        )  # fmt: skip


class FakeStock:
    backend = "mock"

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def lookup(self, query, service_type=None):  # noqa: ANN001
        self.calls.append((query, service_type))
        return [StockItem(part_no="SPLITTER-1X8", name="1x8 PLC splitter", name_ta="x", qty=2,
                          location="VAN-07", compatible_service_types=["ftth"], lead_time_days=0)]  # fmt: skip  # noqa: E501


class FakeRequests:
    backend = "mock"

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    async def list_open(self, service_id=None, cabinet_id=None):  # noqa: ANN001
        self.calls.append((service_id, cabinet_id))
        return [ServiceRequestSummary(sr_id="SR-20001", status="open", team="fibre",
                                      cabinet_id="CAB-C14", summary_en="splitter")]  # fmt: skip


@pytest.fixture
def parts():
    events: list = []

    async def emit(msg):  # noqa: ANN001
        events.append(msg)

    netops, stock, reqs, retriever = FakeNetops(), FakeStock(), FakeRequests(), FakeRetriever()
    dispatcher = build_dispatcher(retriever, reqs, stock, netops, timeout_s=1.0)
    ctx = TurnContext("s1", 3, "u1", emit=emit)
    return dispatcher, ctx, events, netops, stock, reqs, retriever


async def test_search_knowledge_shape_citations_and_timings(parts):
    dispatcher, ctx, events, *_, retriever = parts
    out = await dispatcher.handle(
        "search_knowledge",
        {"query_original": "ONT la LOS", "query_en": "ONT LOS", "service_id": "88107"},
        ctx,
    )
    SearchKnowledgeResult.model_validate(out)
    assert [r["chunk_id"] for r in out["results"]] == ["CHAT-20261118-NOC#001", "SOP-FTTH-07#001"]
    assert retriever.calls == [("ONT la LOS", "ONT LOS", "SVC-88107", None)]
    (cites,) = events
    assert cites.type == "citations" and cites.turn_id == 3 and len(cites.items) == 2
    assert (
        cites.items[0].doc_id == "CHAT-20261118-NOC"
        and cites.items[0].uri == "kb://chat/CHAT-20261118-NOC"
    )  # noqa: E501
    assert ctx.citations == ["CHAT-20261118-NOC#001", "SOP-FTTH-07#001"]
    assert ctx.retrieval["total_ms"] == 101.0 and "search_knowledge" in ctx.tool_ms


async def test_each_call_logs_ids_and_arg_names_but_not_the_query(parts, caplog):
    dispatcher, ctx, *_ = parts
    caplog.set_level("INFO", logger="kural.relay.tools")
    args = {"query_original": "ONT la LOS secret-words", "query_en": "x", "service_id": "88107"}
    await dispatcher.handle("search_knowledge", args, ctx)
    (rec,) = [r for r in caplog.records if r.msg == "tool call"]
    assert rec.fields == {
        "session_id": "s1", "turn": 3, "hop": "tool", "tool": "search_knowledge",
        "arg_names": ["query_en", "query_original", "service_id"], "service_id": "SVC-88107",
    }  # fmt: skip
    assert "secret-words" not in caplog.text


async def test_empty_retrieval_says_none_relevant_and_emits_nothing(parts):
    dispatcher, ctx, events, *_ = parts
    dispatcher.handlers["search_knowledge"].retriever = FakeRetriever(items=[])
    out = await dispatcher.handle("search_knowledge", {"query_original": "x", "query_en": "x"}, ctx)
    assert out == {"results": [], "note": "none relevant"} and events == []


async def test_get_service_and_diagnostics_shapes(parts):
    dispatcher, ctx, _, netops, *_ = parts
    svc = await dispatcher.handle("get_service", {"service_id": "S V C 8 8 1 0 7"}, ctx)
    GetServiceResult.model_validate(svc)
    assert set(svc) == {
        "service_id",
        "service_type",
        "plan",
        "area",
        "cabinet_id",
        "devices",
        "open_requests",
    }  # noqa: E501
    diag = await dispatcher.handle("run_diagnostics", {"service_id": "88107", "scope": "line"}, ctx)
    Diagnostics.model_validate(diag)
    assert diag["line"]["flag"] == "los" and "wifi" not in diag  # nulls dropped: fewer tokens
    assert netops.calls == [("get_service", "SVC-88107"), ("diagnose", "SVC-88107", "line")]


async def test_stock_filters_by_the_service_type(parts):
    dispatcher, ctx, _, _, stock, *_ = parts
    out = await dispatcher.handle(
        "check_van_stock", {"part_query": "splitter", "service_id": "88107"}, ctx
    )  # noqa: E501
    CheckVanStockResult.model_validate(out)
    assert out["items"][0] == {"part_no": "SPLITTER-1X8", "name": "1x8 PLC splitter", "qty": 2,
                               "location": "VAN-07", "lead_time_days": 0}  # fmt: skip
    await dispatcher.handle("check_van_stock", {"part_query": "x", "service_id": "SVC-99999"}, ctx)
    assert stock.calls == [("splitter", "ftth"), ("x", None)]  # unknown service: no filter


async def test_open_requests_normalises_the_cabinet(parts):
    dispatcher, ctx, *_, reqs, _ = parts
    out = await dispatcher.handle("get_open_requests", {"cabinet_id": "C-14"}, ctx)
    GetOpenRequestsResult.model_validate(out)
    assert reqs.calls == [(None, "CAB-C14")] and out["items"][0]["sr_id"] == "SR-20001"


@pytest.mark.parametrize(
    ("name", "args", "code"),
    [
        ("teleport", {}, "unknown_tool"),
        ("propose_service_request", {}, "not_available_yet"),
        ("get_service", {}, "invalid_arguments"),
        ("run_diagnostics", {"service_id": "88107", "scope": "radio"}, "invalid_arguments"),
        ("get_service", {"service_id": "SVC-99999"}, "not_found"),
        ("get_service", {"service_id": "SVC-00000"}, "backend_unavailable"),
    ],
)
async def test_errors_use_the_contract_shape(parts, name, args, code):
    dispatcher, ctx, *_ = parts
    out = await dispatcher.handle(name, args, ctx)
    assert out["error"] == code and out["instruction"] == INSTRUCTIONS[code]


async def test_timeout_and_unexpected_exceptions_never_raise(parts):
    dispatcher, ctx, *_ = parts
    dispatcher.handlers["search_knowledge"].retriever = FakeRetriever(delay=5)
    dispatcher.timeout_s = 0.05
    out = await dispatcher.handle("search_knowledge", {"query_original": "x", "query_en": "x"}, ctx)
    assert out["error"] == "timeout" and ctx.tool_ms["search_knowledge"] < 1000

    class Broken:
        async def search(self, *a, **k):  # noqa: ANN002, ANN003
            raise KeyError("bug")

    dispatcher.handlers["search_knowledge"].retriever = Broken()
    dispatcher.timeout_s = 1
    out = await dispatcher.handle("search_knowledge", {"query_original": "x", "query_en": "x"}, ctx)
    assert out["error"] == "backend_unavailable"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("88107", "SVC-88107"), ("svc 88107", "SVC-88107"), ("S V C-8 8 1 0 7", "SVC-88107"),
     ("SVC-88107", "SVC-88107"), ("ABC", "ABC"), (None, None), ("  ", None)],
)  # fmt: skip
def test_service_id(raw, expected):
    assert service_id(raw) == expected


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("C-14", "CAB-C14"), ("c14", "CAB-C14"), ("CAB C14", "CAB-C14"), ("cab-c16", "CAB-C16"),
     ("C-19", "C-19"), (None, None)],
)  # fmt: skip
def test_cabinet_id(raw, expected):
    assert cabinet_id(raw) == expected


async def test_read_tools_against_ops_mock_on_the_emulator(ops_client):
    """The real mock adapters → ops-mock → Firestore emulator: contract shapes end to end."""
    from kural.relay.adapters.factory import (
        get_network_ops_adapter,
        get_service_request_adapter,
        get_stock_adapter,
    )
    from kural.shared.config import Settings

    s = Settings(_env_file=None, ops_mock_url="http://localhost:8081")
    dispatcher = build_dispatcher(
        FakeRetriever(),
        get_service_request_adapter(s, ops_client),
        get_stock_adapter(s, ops_client),
        get_network_ops_adapter(s, ops_client),
        timeout_s=5,
    )
    ctx = TurnContext("s", 1, "u")
    diag = await dispatcher.handle("run_diagnostics", {"service_id": "88107", "scope": "line"}, ctx)
    assert diag["line"] == {"ont_status": "los", "optical_rx_dbm": -31.2, "flag": "los"}
    svc = await dispatcher.handle("get_service", {"service_id": "SVC-88107"}, ctx)
    assert svc["cabinet_id"] == "CAB-C14" and svc["open_requests"] == 0
    stock = await dispatcher.handle(
        "check_van_stock", {"part_query": "STB-HD", "service_id": "SVC-88126"}, ctx
    )  # noqa: E501
    assert any(i["qty"] == 0 and i["lead_time_days"] == 1 for i in stock["items"])
    assert (await dispatcher.handle("get_open_requests", {"cabinet_id": "C-14"}, ctx)) == {
        "items": []
    }  # noqa: E501
    missing = await dispatcher.handle("get_service", {"service_id": "SVC-99999"}, ctx)
    assert missing["error"] == "not_found"
