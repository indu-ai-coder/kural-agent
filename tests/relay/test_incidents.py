"""Recent incidents on a service's cabinet (decisions 41, 42): picking, guardrails, wiring."""

from __future__ import annotations

import asyncio
from datetime import date

from kural.relay.dispatcher import build_dispatcher
from kural.relay.incidents import FirestoreIncidentIndex, IncidentMap, build_map, pick_incidents
from kural.relay.retriever import Hit
from kural.relay.tools import TurnContext
from kural.shared.models import GetServiceResult, ServiceInfo
from tests.relay.test_dispatcher import (
    SERVICE,
    FakeNetops,
    FakeRequests,
    FakeRetriever,
    FakeStock,
)


def hit(chunk_id, source_type, text, when, cabinets=("CAB-C14",)) -> Hit:  # noqa: ANN001
    doc = chunk_id.split("#")[0]
    data = {
        "doc_id": doc, "source_type": source_type, "title": doc, "lang": "ta", "text": text,
        "cabinet_ids": list(cabinets), "safety_critical": False, "doc_date": when,
    }  # fmt: skip
    return Hit(chunk_id, 1.0, data)


NEWEST = date(2026, 11, 24)
HITS = [
    hit("TKT-5521#001", "ticket", "failed 1x8 splitter port on CAB-C14", "2026-08-12"),  # > 90 d
    hit("TKT-5533#001", "ticket", "SVC-88105 on CAB-C14: mesh node reboots", "2026-10-27"),
    hit("SOP-FTTH-07#003", "sop", "check the cabinet splitter CAB-C14", None),  # not an incident
    hit("CHAT-20261118-NOC#002", "chat", "fibre team will check", "2026-11-18"),
    hit("CHAT-20261118-NOC#001", "chat", "22:40 CAB-C14 splitter alarm, 9 LOS", "2026-11-18"),
    hit("TKT-5540#001", "ticket", "CAB-C14 door", None),  # undated: never shown
    hit("TKT-5400#001", "ticket", "C16 cabinet", "2026-11-20", cabinets=("CAB-C16",)),
    hit("TKT-5401#001", "ticket", "CAB-C1 fault", "2026-11-21", cabinets=("CAB-C1",)),
]


def ids(hits: list[Hit]) -> list[str]:
    return [h.chunk_id for h in hits]


def test_recent_dated_incidents_on_exactly_this_cabinet_newest_first() -> None:
    picked = pick_incidents(HITS, "CAB-C14", 5, NEWEST, 90)
    assert ids(picked) == ["CHAT-20261118-NOC#001", "TKT-5533#001"]  # TKT-5521 is 104 days old


def test_the_age_window_is_relative_to_the_newest_corpus_date() -> None:
    assert "TKT-5521#001" in ids(pick_incidents(HITS, "CAB-C14", 5, NEWEST, 110))
    assert pick_incidents(HITS, "CAB-C14", 5, date(2027, 6, 1), 90) == []
    assert pick_incidents(HITS, "CAB-C14", 5, None, 90) == []


def test_cabinet_match_is_exact_and_limit_applies() -> None:
    assert ids(pick_incidents(HITS, "CAB-C1", 5, NEWEST, 90)) == ["TKT-5401#001"]  # not C14/C16
    assert ids(pick_incidents(HITS, "CAB-C14", 1, NEWEST, 90)) == ["CHAT-20261118-NOC#001"]
    assert pick_incidents(HITS, "CAB-C99", 2, NEWEST, 90) == []


def test_same_date_puts_chats_before_tickets() -> None:
    hits = [
        hit("TKT-1#001", "ticket", "x", "2026-11-18"),
        hit("CHAT-1#001", "chat", "y", "2026-11-18"),
    ]
    assert ids(pick_incidents(hits, "CAB-C14", 2, NEWEST, 90)) == ["CHAT-1#001", "TKT-1#001"]


def test_build_map_indexes_by_tag_and_finds_the_newest_date() -> None:
    m = build_map(HITS)
    assert m.newest == date(2026, 11, 21)
    assert {h.chunk_id for h in m.by_cabinet["CAB-C16"]} == {"TKT-5400#001"}


class FakeIncidents:
    def __init__(self, hits=None, fail: bool = False) -> None:  # noqa: ANN001
        self.map = build_map(HITS if hits is None else hits)
        self.fail = fail
        self.calls = 0

    async def snapshot(self) -> IncidentMap:
        self.calls += 1
        if self.fail:
            raise RuntimeError("firestore down")
        return IncidentMap(self.map.by_cabinet, NEWEST)


def dispatcher_with(incidents, events: list, netops=None):  # noqa: ANN001, ANN201
    async def emit(msg):  # noqa: ANN001
        events.append(msg)

    d = build_dispatcher(
        FakeRetriever(), FakeRequests(), FakeStock(), netops or FakeNetops(), timeout_s=1.0,
        incidents=incidents, incidents_max=2, incidents_max_age_days=90,
    )  # fmt: skip
    return d, TurnContext("s1", 4, "u1", emit=emit)


async def test_get_service_adds_dated_incidents_framed_as_context_and_cites_them() -> None:
    events: list = []
    dispatcher, ctx = dispatcher_with(FakeIncidents(), events)
    out = await dispatcher.handle("get_service", {"service_id": "88107"}, ctx)
    GetServiceResult.model_validate(out)
    incidents = out["related_incidents"]
    assert [(i["chunk_id"], i["date"]) for i in incidents] == [
        ("CHAT-20261118-NOC#001", "2026-11-18"),
        ("TKT-5533#001", "2026-10-27"),
    ]
    note = out["related_incidents_note"]
    assert "CAB-C14" in note and "not a confirmed cause" in note
    (cites,) = events
    assert [c.doc_id for c in cites.items] == ["CHAT-20261118-NOC", "TKT-5533"]
    assert ctx.citations == ["CHAT-20261118-NOC#001", "TKT-5533#001"]


async def test_no_incidents_for_dth_failures_or_empty_results() -> None:
    class DthNetops(FakeNetops):
        async def get_service(self, sid):  # noqa: ANN001
            return ServiceInfo(**{**SERVICE.model_dump(), "service_type": "dth"})

    dth = FakeIncidents()
    cases = [
        (dth, DthNetops()),
        (FakeIncidents(fail=True), None),
        (FakeIncidents(hits=[]), None),
        (None, None),
    ]
    for incidents, netops in cases:
        events: list = []
        dispatcher, ctx = dispatcher_with(incidents, events, netops)
        out = await dispatcher.handle("get_service", {"service_id": "SVC-88107"}, ctx)
        assert "related_incidents" not in out and "related_incidents_note" not in out
        assert events == []
    assert dth.calls == 0  # DTH never even looks


async def test_index_loads_once_and_survives_a_slow_first_load() -> None:
    index = FirestoreIncidentIndex(db=None, timeout_s=0.05)
    loads: list[int] = []

    async def fake_load_all() -> IncidentMap:
        loads.append(1)
        await asyncio.sleep(0.1)  # slower than the caller's budget
        return build_map(HITS)

    index._load_all = fake_load_all  # type: ignore[method-assign]
    try:
        await index.snapshot()
        raise AssertionError("expected a timeout on the cold load")
    except TimeoutError:
        pass
    await asyncio.sleep(0.1)  # the load finished in the background
    assert (await index.snapshot()).newest == date(2026, 11, 21) and loads == [1]


def test_warm_without_a_loop_is_a_no_op() -> None:
    index = FirestoreIncidentIndex(db=None)
    index.warm()
    assert index._task is None


async def test_warm_inside_a_loop_starts_the_load() -> None:
    index = FirestoreIncidentIndex(db=None)

    async def fake_load_all() -> IncidentMap:
        return build_map(HITS)

    index._load_all = fake_load_all  # type: ignore[method-assign]
    index.warm()
    assert index._task is not None and (await index.snapshot()).by_cabinet["CAB-C14"]


async def test_firestore_index_on_the_emulator(ops_db) -> None:
    for h in HITS:
        await ops_db.collection("kb_chunks").document(h.chunk_id).set(h.data | {"embedding": [0.1]})
    snap = await FirestoreIncidentIndex(ops_db).snapshot()
    on_c14 = {h.chunk_id for h in snap.by_cabinet["CAB-C14"]}
    assert "SOP-FTTH-07#003" not in on_c14 and "TKT-5533#001" in on_c14  # chats/tickets only
    assert "embedding" not in snap.by_cabinet["CAB-C14"][0].data  # projection keeps it small
    assert snap.newest == date(2026, 11, 21)
    picked = pick_incidents(snap.by_cabinet["CAB-C14"], "CAB-C14", 2, snap.newest, 90)
    assert ids(picked) == ["CHAT-20261118-NOC#001", "TKT-5533#001"]
