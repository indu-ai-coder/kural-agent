"""Related incidents on a service's cabinet (decision 41): pure picking + get_service wiring."""

from __future__ import annotations

import asyncio

from kural.relay.dispatcher import build_dispatcher
from kural.relay.incidents import pick_incidents
from kural.relay.retriever import Hit
from kural.relay.tools import TurnContext
from kural.shared.models import GetServiceResult
from tests.relay.test_dispatcher import FakeNetops, FakeRequests, FakeRetriever, FakeStock


def hit(chunk_id: str, source_type: str, text: str, cabinets=("CAB-C14",)) -> Hit:  # noqa: ANN001
    doc = chunk_id.split("#")[0]
    data = {
        "doc_id": doc, "source_type": source_type, "title": doc, "lang": "ta", "text": text,
        "cabinet_ids": list(cabinets), "safety_critical": False,
    }  # fmt: skip
    return Hit(chunk_id, 1.0, data)


HITS = [
    hit("TKT-5521#001", "ticket", "August: failed 1x8 splitter port on CAB-C14"),
    hit("SOP-FTTH-07#003", "sop", "check the cabinet splitter CAB-C14"),  # not an incident
    hit("CHAT-20261118-NOC#002", "chat", "fibre team will check in the morning"),
    hit("CHAT-20261118-NOC#001", "chat", "22:40 CAB-C14 splitter alarm, 9 customers LOS"),
    hit("WIKI-03#001", "wiki", "cabinet list CAB-C11..CAB-C16"),  # not an incident
    hit("TKT-5400#001", "ticket", "C16 cabinet door", cabinets=("CAB-C16",)),  # other cabinet
]


def test_picks_chats_then_tickets_one_chunk_per_doc_naming_the_cabinet() -> None:
    picked = pick_incidents(HITS, "CAB-C14", limit=2)
    assert [h.chunk_id for h in picked] == ["CHAT-20261118-NOC#001", "TKT-5521#001"]


def test_limit_and_no_match() -> None:
    assert [h.chunk_id for h in pick_incidents(HITS, "CAB-C14", limit=1)] == [
        "CHAT-20261118-NOC#001"
    ]
    assert pick_incidents(HITS, "CAB-C99", limit=2) == []


def test_a_ticket_naming_the_service_beats_a_newer_one_on_the_same_cabinet() -> None:
    hits = [*HITS, hit("TKT-5533#001", "ticket", "SVC-88105 on CAB-C14: mesh node reboots")]
    hits[0] = hit("TKT-5521#001", "ticket", "SVC-88107 on CAB-C14: failed 1x8 splitter port")
    assert [h.chunk_id for h in pick_incidents(hits, "CAB-C14", 2, "SVC-88107")] == [
        "CHAT-20261118-NOC#001",
        "TKT-5521#001",
    ]
    assert pick_incidents(hits, "CAB-C14", 2)[1].chunk_id == "TKT-5533#001"  # no service: newest


async def test_firestore_index_loads_once_and_survives_a_slow_first_load() -> None:
    from kural.relay.incidents import FirestoreIncidentIndex

    index = FirestoreIncidentIndex(db=None, timeout_s=0.05)
    loads: list[int] = []

    async def fake_load_all() -> dict[str, list[Hit]]:
        loads.append(1)
        await asyncio.sleep(0.1)  # slower than the caller's budget
        return {"CAB-C14": HITS[:2]}

    index._load_all = fake_load_all  # type: ignore[method-assign]
    try:
        await index.by_cabinet("CAB-C14")
        raise AssertionError("expected a timeout on the cold load")
    except TimeoutError:
        pass
    await asyncio.sleep(0.1)  # the load finished in the background
    assert len(await index.by_cabinet("CAB-C14")) == 2
    assert await index.by_cabinet("CAB-C16") == [] and loads == [1]


def test_newer_doc_first_within_a_type_and_first_chunk_when_none_names_the_cabinet() -> None:
    hits = [hit("TKT-5521#002", "ticket", "replaced"), hit("TKT-5521#001", "ticket", "x"),
            hit("TKT-5530#001", "ticket", "y")]  # fmt: skip
    assert [h.chunk_id for h in pick_incidents(hits, "CAB-C14", limit=3)] == [
        "TKT-5530#001",
        "TKT-5521#001",
    ]


class FakeIncidents:
    def __init__(self, hits=None, fail: bool = False, delay: float = 0.0) -> None:  # noqa: ANN001
        self.hits = HITS if hits is None else hits
        self.fail, self.delay = fail, delay
        self.calls: list[str] = []

    async def by_cabinet(self, cabinet_id: str) -> list[Hit]:
        self.calls.append(cabinet_id)
        await asyncio.sleep(self.delay)
        if self.fail:
            raise RuntimeError("firestore down")
        return self.hits


def dispatcher_with(incidents, events: list):  # noqa: ANN001, ANN201
    async def emit(msg):  # noqa: ANN001
        events.append(msg)

    d = build_dispatcher(
        FakeRetriever(), FakeRequests(), FakeStock(), FakeNetops(), timeout_s=1.0,
        incidents=incidents, incidents_max=2,
    )  # fmt: skip
    return d, TurnContext("s1", 4, "u1", emit=emit)


async def test_get_service_carries_related_incidents_and_cites_them() -> None:
    events: list = []
    incidents = FakeIncidents()
    dispatcher, ctx = dispatcher_with(incidents, events)
    out = await dispatcher.handle("get_service", {"service_id": "88107"}, ctx)
    GetServiceResult.model_validate(out)
    assert incidents.calls == ["CAB-C14"]
    assert [i["chunk_id"] for i in out["related_incidents"]] == [
        "CHAT-20261118-NOC#001",
        "TKT-5521#001",
    ]
    assert "splitter alarm" in out["related_incidents"][0]["snippet"]
    (cites,) = events
    assert cites.turn_id == 4
    assert [c.doc_id for c in cites.items] == ["CHAT-20261118-NOC", "TKT-5521"]
    assert ctx.citations == ["CHAT-20261118-NOC#001", "TKT-5521#001"]


async def test_incident_lookup_failure_or_none_still_returns_the_service() -> None:
    for incidents in (FakeIncidents(fail=True), FakeIncidents(hits=[]), None):
        events: list = []
        dispatcher, ctx = dispatcher_with(incidents, events)
        out = await dispatcher.handle("get_service", {"service_id": "SVC-88107"}, ctx)
        assert out["cabinet_id"] == "CAB-C14" and "related_incidents" not in out
        assert events == []


async def test_firestore_index_matches_the_cabinet_tag_on_the_emulator(ops_db) -> None:
    from kural.relay.incidents import FirestoreIncidentIndex

    for h in HITS:
        await ops_db.collection("kb_chunks").document(h.chunk_id).set(h.data | {"embedding": [0.1]})
    hits = await FirestoreIncidentIndex(ops_db).by_cabinet("CAB-C14")
    chats_and_tickets_on_c14 = {"TKT-5521#001", "CHAT-20261118-NOC#001", "CHAT-20261118-NOC#002"}
    assert {h.chunk_id for h in hits} == chats_and_tickets_on_c14
    assert "embedding" not in hits[0].data  # projection keeps results small
    picked = pick_incidents(hits, "CAB-C14", limit=2)
    assert [h.chunk_id for h in picked] == ["CHAT-20261118-NOC#001", "TKT-5521#001"]


def test_warm_without_a_loop_is_a_no_op() -> None:
    from kural.relay.incidents import FirestoreIncidentIndex

    index = FirestoreIncidentIndex(db=None)
    index.warm()
    assert index._task is None


async def test_warm_inside_a_loop_starts_the_load() -> None:
    from kural.relay.incidents import FirestoreIncidentIndex

    index = FirestoreIncidentIndex(db=None)

    async def fake_load_all() -> dict[str, list[Hit]]:
        return {"CAB-C14": HITS[:1]}

    index._load_all = fake_load_all  # type: ignore[method-assign]
    index.warm()
    assert index._task is not None and len(await index.by_cabinet("CAB-C14")) == 1
