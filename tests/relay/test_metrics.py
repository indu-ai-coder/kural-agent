"""T13 metrics: one latency event + one turns doc per user turn, grounded, cost, TTFA, hops,
read-back fidelity, resolved vs escalated, transcripts only with STORE_TRANSCRIPTS."""

from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime

import pytest
from google.genai import types

from kural.relay.dispatcher import Dispatcher
from kural.relay.live_session import LiveSessionManager
from kural.relay.metrics import (
    FirestoreTurnStore,
    MemoryTurnStore,
    MetricsConfig,
    TimedAdapter,
    TurnRecorder,
    cost_usd,
    peak,
    usage_from,
)
from kural.relay.session_store import MemorySessionStore
from kural.shared.models import (
    ActionUpdateMsg,
    GetServiceArgs,
    LatencyMsg,
    PostCheck,
    SessionDoc,
    TurnMetrics,
    TurnUsage,
)
from tests.fakes.fake_live import (
    FakeConnect,
    FakeLiveSession,
    WaitFor,
    agent_says,
    audio,
    tool_call,
    turn_complete,
)
from tests.relay.test_live_session import ListSink, finish, until

CFG = MetricsConfig(finalize_grace_s=0.05, speech_peak=1000)
SR = "Raise a P1 service request to the fibre team for cabinet CAB-C14: splitter fault. Confirm?"


def usage_msg(prompt: dict[str, int], response: dict[str, int], thoughts: int = 0):  # noqa: ANN201
    def details(d: dict[str, int]) -> list[types.ModalityTokenCount]:
        return [types.ModalityTokenCount(modality=k, token_count=v) for k, v in d.items()]

    meta = types.UsageMetadata(
        prompt_tokens_details=details(prompt), response_tokens_details=details(response),
        thoughts_token_count=thoughts,
    )  # fmt: skip
    return types.LiveServerMessage(usage_metadata=meta)


class ScriptedDispatcher:
    """search_knowledge → results + timings; propose_* → a read-back; others → ok."""

    async def handle(self, name, args, ctx):  # noqa: ANN001, ANN201
        if name == "search_knowledge" and ctx.metrics is not None:
            ctx.metrics.add_retrieval({"embed_ms": 40.0, "knn_ms": 60.0, "total_ms": 101.0})
            ctx.citations.append("SOP-FTTH-07#001")
            return {"results": []}
        if name.startswith("propose_"):
            ctx.readbacks.append(args["readback"])
            return {"confirmation_id": "ca_AAAAAAAAAAAA", "readback_text": args["readback"]}
        return {"ok": True}


async def make(live: FakeLiveSession, cfg: MetricsConfig = CFG):  # noqa: ANN201
    store, turns, sink = MemorySessionStore(), MemoryTurnStore(), ListSink()
    await store.create(SessionDoc(session_id="s1", uid_hash="u1", model_id="m",
                                  started_at=datetime(2026, 12, 4, tzinfo=UTC)))  # fmt: skip
    mgr = LiveSessionManager(
        connect=FakeConnect(live), build_config=lambda h: types.LiveConnectConfig(),
        model_id="m", sink=sink, dispatcher=ScriptedDispatcher(), store=store,
        session_id="s1", uid_hash="u1", backoff_s=(0.0,), metrics=cfg, turns=turns,
    )  # fmt: skip
    return mgr, sink, turns, store


async def run(mgr: LiveSessionManager, texts: list[str], sink: ListSink, n_latency: int) -> None:
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 1)
    for i, text in enumerate(texts):
        await mgr.push_text(text)
        await until(lambda i=i: len(sink.of("latency")) >= min(i + 1, n_latency), timeout=5)
    await finish(mgr, task)
    await mgr.metrics.flush()


# ------------------------------------------------------------------ one event + one doc per turn
async def test_one_latency_event_and_one_turns_doc_per_user_turn_even_in_parts():
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["SVC-88107 LOS"]),
        agent_says("Paakuren. "), audio(), turn_complete(),  # an acknowledgement first
        tool_call("search_knowledge", "fc-1", query_original="LOS", query_en="LOS"),
        WaitFor(lambda s: len(s.tool_responses) == 1),
        agent_says("Drop cable power check pannunga."), audio(), turn_complete(),  # the answer
        WaitFor(lambda s: len(s.sent_text) == 2),
        agent_says("Seri."), audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, turns, _ = await make(live)
    await run(mgr, ["SVC-88107 LOS", "nandri"], sink, n_latency=2)
    events = sink.of("latency")
    assert [e.turn_id for e in events] == [1, 2]  # exactly one each, not one per model part
    assert sorted(turns.docs) == ["s1_0001", "s1_0002"]
    for doc in turns.docs.values():
        TurnMetrics.model_validate(doc)
    LatencyMsg.model_validate(events[0].model_dump())


async def test_grounded_only_when_search_knowledge_ran_and_retrieval_hops_add_up():
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["q1"]),
        tool_call("search_knowledge", "fc-1", query_original="q", query_en="q"),
        # different args: an identical second call would be answered from the dedupe cache
        # (decision 60) and add no retrieval hops
        tool_call("search_knowledge", "fc-2", query_original="q2", query_en="q2"),
        WaitFor(lambda s: len(s.tool_responses) == 2),
        agent_says("SOP padi..."), audio(), turn_complete(),
        WaitFor(lambda s: len(s.sent_text) == 2), agent_says("Seri."), audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, turns, _ = await make(live)
    await run(mgr, ["q1", "q2"], sink, n_latency=2)
    first, second = sink.of("latency")
    assert first.grounded and not second.grounded
    assert first.hops.embed_ms == 80.0 and first.hops.knn_ms == 120.0
    assert first.hops.retrieval_ms == 202.0 and first.hops.tool_total_ms is not None
    doc = turns.docs["s1_0001"]
    assert doc["grounded"] and [t["name"] for t in doc["tools"]] == ["search_knowledge"] * 2
    assert doc["citations"] == ["SOP-FTTH-07#001", "SOP-FTTH-07#001"]
    assert doc["outcome"] == "answered" and turns.docs["s1_0002"]["outcome"] is None


# ------------------------------------------------------------------ cost
def test_usage_block_to_tokens_and_cost():
    msg = usage_msg({"TEXT": 20, "AUDIO": 59}, {"TEXT": 7, "AUDIO": 56}, thoughts=102)
    u = usage_from(msg.usage_metadata)
    assert u == TurnUsage(input_audio_tokens=59, input_text_tokens=20, output_audio_tokens=56,
                          output_text_tokens=7, thinking_tokens=102)  # fmt: skip
    cfg = MetricsConfig(price_audio_in=3.0, price_audio_out=12.0, price_text_in=0.5,
                        price_text_out=2.0)  # fmt: skip
    expected = (59 * 3.0 + 56 * 12.0 + 20 * 0.5 + (7 + 102) * 2.0) / 1_000_000
    assert cost_usd(u, cfg) == round(expected, 6)


async def test_a_turns_cost_sums_every_usage_block_in_it():
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["q"]),
        agent_says("Paakuren."), audio(), usage_msg({"TEXT": 10}, {"AUDIO": 50}), turn_complete(),
        agent_says("Answer."), audio(), usage_msg({"TEXT": 10, "AUDIO": 50}, {"AUDIO": 100}),
        turn_complete(),
    ])  # fmt: skip
    mgr, sink, turns, _ = await make(live)
    await run(mgr, ["q"], sink, n_latency=1)
    usage = turns.docs["s1_0001"]["usage"]
    assert usage["input_text_tokens"] == 20 and usage["output_audio_tokens"] == 150
    expected = (20 * 0.5 + 50 * 3.0 + 150 * 12.0) / 1_000_000
    assert sink.of("latency")[0].cost_est_usd == round(expected, 6)


# ------------------------------------------------------------------ TTFA and relay hop
async def test_client_ttfa_and_relay_first_audio_hop():
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["q"]),
        agent_says("A"), audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, _, _ = await make(live)
    mgr.on_vad_end(1000.0)
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 1)
    await mgr.push_text("q")
    await until(lambda: sink.audio)
    mgr.on_playback_started(1, 1840.0, None)  # client: 840 ms after its own vad_end
    await until(lambda: sink.of("latency"))
    await finish(mgr, task)
    (event,) = sink.of("latency")
    assert event.ttfa_ms == 840.0
    assert event.hops.relay_first_audio_ms is not None and event.hops.relay_first_audio_ms >= 0


def test_client_sent_ttfa_wins_and_speech_frames_set_the_user_end():
    rec = TurnRecorder(3)
    assert peak(b"\x00\x00" * 320) == 0 and peak((3000).to_bytes(2, "little", signed=True)) == 3000
    rec.first_audio(10.0, 9.25)
    assert rec.relay_first_audio_ms == 750.0
    rec.first_audio(11.0, 9.25)  # only the first model audio counts
    assert rec.relay_first_audio_ms == 750.0


async def test_adapter_time_lands_on_the_turn_through_the_dispatcher():
    class SlowAdapter:
        backend = "mock"

        async def get_service(self, sid):  # noqa: ANN001, ANN201
            await asyncio.sleep(0.05)
            return {"service_id": sid}

    class Handler:
        name = "get_service"
        args_model = GetServiceArgs

        def __init__(self, netops):  # noqa: ANN001
            self.netops = netops

        async def run(self, args, ctx):  # noqa: ANN001, ANN201
            await self.netops.get_service("SVC-88107")
            return {"ok": True}

    from kural.relay.tools import TurnContext

    rec = TurnRecorder(1)
    ctx = TurnContext("s1", 1, "u1", metrics=rec)
    out = await Dispatcher([Handler(TimedAdapter(SlowAdapter()))], timeout_s=2).handle(
        "get_service", {"service_id": "SVC-88107"}, ctx
    )
    assert out == {"ok": True} and rec.adapter_ms >= 45 and rec.hops().adapter_ms >= 45
    assert TimedAdapter(SlowAdapter()).backend == "mock"


# ------------------------------------------------------------------ read-back fidelity
async def test_readback_mismatch_count_and_rate_per_session():
    wrong = "Raise a P2 SR to the noc team. Confirm?"
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["SR podunga"]),
        tool_call("propose_service_request", "fc-1", readback=SR),
        WaitFor(lambda s: len(s.tool_responses) == 1), agent_says(SR), audio(), turn_complete(),
        WaitFor(lambda s: len(s.sent_text) == 2),
        tool_call("propose_service_request", "fc-2", readback=SR),
        WaitFor(lambda s: len(s.tool_responses) == 2), agent_says(wrong), audio(), turn_complete(),
        WaitFor(lambda s: len(s.sent_text) == 3), agent_says("Seri."), audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, turns, store = await make(live)
    await run(mgr, ["SR podunga", "innoru SR", "ok"], sink, n_latency=3)
    first, second, third = sink.of("latency")
    assert first.readback_matched is True and (
        first.readback_checks,
        first.readback_mismatches,
    ) == (1, 0)
    assert second.readback_matched is False and second.readback_mismatch_rate == 0.5
    assert third.readback_matched is None and third.readback_checks == 2  # no proposal
    doc = turns.docs["s1_0002"]
    assert doc["readback"]["matched"] is False and "p1" in doc["readback"]["missing"]
    assert (doc["readback_checks"], doc["readback_mismatches"]) == (2, 1)
    stats = mgr.metrics.stats.as_doc()
    assert stats["readback_checks"] == 2 and stats["readback_mismatches"] == 1


# ------------------------------------------------------------------ resolved vs escalated
def committed(action_type: str, flag: str | None = None) -> ActionUpdateMsg:
    check = PostCheck(flag=flag, summary_en="x") if flag else None
    return ActionUpdateMsg(confirmation_id="ca_AAAAAAAAAAAA", action_type=action_type,
                           status="committed", external_id="X-1", post_check=check)  # fmt: skip


@pytest.mark.parametrize(
    ("events", "turn_outcome", "session"),
    [
        ([committed("create_service_request")], "escalated", ("escalated", False, True)),
        ([committed("remote_fix", "ok")], "fixed", ("resolved", True, False)),
        ([committed("remote_fix", "congested")], None, ("open", False, False)),
        ([committed("remote_fix", "ok"), committed("create_service_request")], "escalated",
         ("escalated", True, True)),
    ],
)  # fmt: skip
async def test_resolved_vs_escalated(events, turn_outcome, session):
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["sari"]), agent_says("Done."), audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, turns, store = await make(live)
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 1)
    await mgr.push_text("sari")
    for event in events:
        await mgr.send(event)  # what the guard emits (voice or UI path)
    await until(lambda: sink.of("latency"))
    await finish(mgr, task)
    assert turns.docs["s1_0001"]["outcome"] == turn_outcome
    stats = mgr.metrics.stats
    assert (stats.outcome, stats.resolved, stats.escalated) == session
    await store.close("s1", 1, {}, stats=stats.as_doc())
    assert store.docs["s1"]["outcome"] == session[0]


# ------------------------------------------------------------------ transcripts
@pytest.mark.parametrize("store_transcripts", [False, True])
async def test_transcripts_are_stored_only_when_allowed_and_never_logged(store_transcripts, caplog):
    caplog.set_level(logging.DEBUG, logger="kural")
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["secret-question 88107"]),
        agent_says("secret-answer"), audio(), turn_complete(),
    ])  # fmt: skip
    cfg = MetricsConfig(finalize_grace_s=0.05, store_transcripts=store_transcripts)
    mgr, sink, turns, _ = await make(live, cfg)
    await run(mgr, ["secret-question 88107"], sink, n_latency=1)
    doc = turns.docs["s1_0001"]
    if store_transcripts:
        assert doc["transcript_in"] == "secret-question 88107"
        assert doc["transcript_out"] == "secret-answer"
    else:
        assert doc["transcript_in"] is None and doc["transcript_out"] is None
    assert doc["lang_detected"] is not None  # the language tag is not the transcript
    assert "secret" not in caplog.text


# ------------------------------------------------------------------ Firestore
async def test_firestore_turn_store_on_the_emulator(ops_db):
    doc = TurnMetrics(session_id="s9", turn_id=7, grounded=True, cost_est_usd=0.0012)
    await FirestoreTurnStore(ops_db).write("s9", doc)
    snap = await ops_db.collection("turns").document("s9_0007").get()
    assert snap.exists and snap.to_dict()["grounded"] and snap.to_dict()["cost_est_usd"] == 0.0012


async def test_a_turn_without_vad_end_gets_no_ttfa_from_the_previous_turn():
    """T14 live turns 11/12: turn 12 sent no vad_end (ttfa_ms null) but the relay reported
    6657 ms = turn 12's playback (171697.9) - turn 11's vad_end (165040.9)."""
    from kural.relay.metrics import TurnSnapshot, TurnTracker

    def snapshot() -> TurnSnapshot:
        return TurnSnapshot(user_text="", spoken="", lang=None, citations=[], readback=None)

    async def send(_msg) -> None:  # noqa: ANN001
        return None

    tracker = TurnTracker(CFG, "s1", None, send, snapshot)
    tracker.start(11)
    tracker.vad_end(165_040.9)
    tracker.playback_started(11, 166_609.1, None)
    assert tracker.rec is not None and tracker.rec.client_ttfa_ms == 1568.2
    tracker.start(12)  # the barge-in "Stop." turn: the client had no vad_end for it
    tracker.playback_started(12, 171_697.9, None)
    assert tracker.rec is not None and tracker.rec.client_ttfa_ms is None
    tracker.vad_end(171_000.0)  # a vad_end that does belong to turn 12 still counts
    tracker.playback_started(12, 171_697.9, None)
    assert tracker.rec.client_ttfa_ms == 697.9
    await tracker.flush()  # turn 11's publish ran; nothing left pending
