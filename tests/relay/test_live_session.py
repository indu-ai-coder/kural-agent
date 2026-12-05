"""LiveSessionManager with FakeLiveSession: pumps, turns, tools, resumption, reconnects."""

from __future__ import annotations

import asyncio

import pytest
from google.genai import types

from kural.relay.live_session import (
    LiveFatal,
    LiveSessionManager,
    duration_ms,
    is_reconnectable,
)
from kural.relay.session_store import MemorySessionStore
from kural.relay.tools import StubDispatcher
from kural.shared.models import SessionDoc
from tests.fakes.fake_live import (
    FakeConnect,
    FakeLiveSession,
    LiveClosed,
    WaitFor,
    agent_says,
    audio,
    go_away,
    interrupted,
    resumption,
    tool_call,
    tool_calls,
    turn_complete,
    user_says,
)


class ListSink:
    def __init__(self) -> None:
        self.events: list = []
        self.audio: list[bytes] = []

    async def send_json(self, msg) -> None:  # noqa: ANN001
        self.events.append(msg)

    async def send_bytes(self, data: bytes) -> None:
        self.audio.append(data)

    def of(self, kind: str) -> list:
        return [e for e in self.events if e.type == kind]


class EchoDispatcher:
    async def handle(self, name, args, ctx):  # noqa: ANN001
        return {"results": [], "echo": name, "turn": ctx.turn}


async def make(connect: FakeConnect, dispatcher=None, handle=None):  # noqa: ANN001
    store = MemorySessionStore()
    await store.create(
        SessionDoc(session_id="s1", uid_hash="u1", model_id="m", started_at="2026-12-02T00:00:00Z")
    )  # noqa: E501
    sink = ListSink()
    mgr = LiveSessionManager(
        connect=connect,
        build_config=lambda h: types.LiveConnectConfig(
            session_resumption=types.SessionResumptionConfig(handle=h)
        ),
        model_id="gemini-3.8-live",
        sink=sink,
        dispatcher=dispatcher or StubDispatcher(),
        store=store,
        session_id="s1",
        uid_hash="u1",
        resume_handle=handle,
        backoff_s=(0.0, 0.0, 0.0),
    )
    return mgr, sink, store


async def until(predicate, timeout: float = 3.0) -> None:  # noqa: ANN001
    async def poll() -> None:
        while not predicate():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(poll(), timeout)


async def finish(mgr: LiveSessionManager, task: asyncio.Task) -> None:
    mgr.close()
    await asyncio.wait_for(task, 3)


# ------------------------------------------------------------------ pumps and turns
async def test_audio_up_and_events_down():
    live = FakeLiveSession([
        WaitFor(lambda s: len(s.sent_audio) >= 3),
        user_says("ONT la LOS "), user_says("red light, enna pannanum?"),
        audio(), agent_says("SOP padi, "), agent_says("drop cable power check pannunga."),
        audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, _ = await make(FakeConnect(live))
    task = asyncio.create_task(mgr.run())
    await until(mgr.connected.is_set)  # the client streams only after `ready`
    for _ in range(3):
        mgr.push_audio(b"\x00" * 640)
    await until(lambda: sink.of("turn_complete"))
    await finish(mgr, task)

    assert len(live.sent_audio) == 3 and len(sink.audio) == 2
    finals = [e for e in sink.of("transcript") if e.final]
    assert [(e.role, e.lang) for e in finals] == [("user", "tanglish"), ("agent", "tanglish")]
    assert finals[0].text == "ONT la LOS red light, enna pannanum?" and finals[0].turn_id == 1
    assert sink.of("turn_complete")[0].turn_id == 1
    assert mgr.lang_counts == {"tanglish": 1}


async def test_interrupted_is_relayed_and_next_transcription_starts_a_new_turn():
    live = FakeLiveSession([
        user_says("first question"), audio(), agent_says("long answer"), interrupted(),
        turn_complete(), user_says("second question"), audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, _ = await make(FakeConnect(live))
    task = asyncio.create_task(mgr.run())
    await until(lambda: len(sink.of("turn_complete")) == 2)
    await finish(mgr, task)
    assert sink.of("interrupted")[0].turn_id == 1
    assert [e.turn_id for e in sink.of("turn_complete")] == [1, 2]


async def test_typed_text_starts_a_turn_and_is_its_transcript():
    live = FakeLiveSession([WaitFor(lambda s: s.sent_text), audio(), turn_complete()])
    mgr, sink, _ = await make(FakeConnect(live))
    task = asyncio.create_task(mgr.run())
    await until(mgr.connected.is_set)
    await mgr.push_text("SVC-88107 LOS, enna pannanum")
    await until(lambda: sink.of("turn_complete"))
    await finish(mgr, task)
    assert live.sent_text == ["SVC-88107 LOS, enna pannanum"]
    user = [e for e in sink.of("transcript") if e.role == "user"]
    assert user[0].final and user[0].turn_id == 1 and user[0].lang == "tanglish"
    assert mgr.context().latest_user_transcript == "SVC-88107 LOS, enna pannanum"


# ------------------------------------------------------------------ tools
async def test_tool_call_is_answered_with_its_id_and_name_is_normalised():
    live = FakeLiveSession(
        [
            user_says("q"),
            tool_call("default_api:search_knowledge", "fc-7", query_original="q", query_en="q"),
        ]
    )  # noqa: E501
    mgr, sink, _ = await make(FakeConnect(live), EchoDispatcher())
    task = asyncio.create_task(mgr.run())
    await until(lambda: live.tool_responses)
    await finish(mgr, task)
    (resp,) = live.tool_responses
    assert resp.id == "fc-7" and resp.response == {
        "results": [],
        "echo": "search_knowledge",
        "turn": 1,
    }  # noqa: E501
    assert [(t.name, t.status) for t in sink.of("tool")] == [
        ("search_knowledge", "started"),
        ("search_knowledge", "ok"),
    ]  # noqa: E501


async def test_stub_dispatcher_answers_not_implemented():
    live = FakeLiveSession([tool_call("get_service", "fc-1", service_id="SVC-88107")])
    mgr, sink, _ = await make(FakeConnect(live))
    task = asyncio.create_task(mgr.run())
    await until(lambda: live.tool_responses)
    await finish(mgr, task)
    assert live.tool_responses[0].response["error"] == "not_implemented"
    assert sink.of("tool")[-1].status == "error"


async def test_a_raising_dispatcher_still_answers():
    class Boom:
        async def handle(self, name, args, ctx):  # noqa: ANN001
            raise RuntimeError("bug")

    live = FakeLiveSession([tool_call("get_service", "fc-2")])
    mgr, _, _ = await make(FakeConnect(live), Boom())
    task = asyncio.create_task(mgr.run())
    await until(lambda: live.tool_responses)
    await finish(mgr, task)
    assert live.tool_responses[0].id == "fc-2" and "error" in live.tool_responses[0].response


async def test_parallel_calls_in_one_message_are_answered_together():
    """Answering each call separately lets the model speak after the first answer and again
    after the second (the repeated sentence seen on Cloud Run); one batch per message."""

    class Staggered:
        async def handle(self, name, args, ctx):  # noqa: ANN001
            await asyncio.sleep(0.05 if name == "run_diagnostics" else 0)
            return {"tool": name}

    live = FakeLiveSession(
        [
            user_says("SVC-88112 wifi slow"),
            tool_calls(
                ("get_service", "fc-a", {"service_id": "SVC-88112"}),
                ("run_diagnostics", "fc-b", {"service_id": "SVC-88112", "scope": "wifi"}),
            ),
        ]
    )
    mgr, sink, _ = await make(FakeConnect(live), Staggered())
    task = asyncio.create_task(mgr.run())
    await until(lambda: live.tool_batches)
    await finish(mgr, task)
    assert live.tool_batches == [["fc-a", "fc-b"]]
    assert {r.id: r.response["tool"] for r in live.tool_responses} == {
        "fc-a": "get_service",
        "fc-b": "run_diagnostics",
    }
    assert [t.status for t in sink.of("tool")].count("ok") == 2  # the screen still sees each


async def test_a_cancelled_call_is_left_out_of_its_batch():
    class Slow:
        async def handle(self, name, args, ctx):  # noqa: ANN001
            if name == "search_knowledge":
                await asyncio.sleep(10)
            return {"tool": name}

    live = FakeLiveSession(
        [
            tool_calls(
                ("get_service", "fc-a", {"service_id": "SVC-88107"}),
                ("search_knowledge", "fc-b", {"query_original": "q", "query_en": "q"}),
            ),
            types.LiveServerMessage(
                tool_call_cancellation=types.LiveServerToolCallCancellation(ids=["fc-b"])
            ),
        ]
    )
    mgr, _, _ = await make(FakeConnect(live), Slow())
    task = asyncio.create_task(mgr.run())
    await until(lambda: live.tool_batches)
    await finish(mgr, task)
    assert live.tool_batches == [["fc-a"]]


# ------------------------------------------------------------------ resumption and reconnects
async def test_resumption_handle_is_stored_and_forwarded():
    live = FakeLiveSession([resumption("h-1"), resumption("h-2")])
    mgr, sink, store = await make(FakeConnect(live))
    task = asyncio.create_task(mgr.run())
    await until(lambda: len(sink.of("resume_update")) == 2)
    await finish(mgr, task)
    assert [e.handle for e in sink.of("resume_update")] == ["h-1", "h-2"]
    assert store.docs["s1"]["resume_handle"] == "h-2" and mgr.handle == "h-2"


async def test_go_away_when_idle_resumes_with_the_latest_handle():
    first = FakeLiveSession([resumption("h-9"), go_away(30)])
    second = FakeLiveSession([user_says("still there?"), audio(), turn_complete()])
    connect = FakeConnect(first, second)
    mgr, sink, _ = await make(connect, handle="h-0")
    task = asyncio.create_task(mgr.run())
    await until(lambda: sink.of("turn_complete"))
    await finish(mgr, task)
    assert connect.handles == ["h-0", "h-9"]
    assert sink.of("go_away")[0].time_left_ms == 30000
    assert not sink.of("reconnecting")  # a planned resume, not a failure


async def test_go_away_mid_reply_waits_for_the_turn_to_finish():
    first = FakeLiveSession([
        resumption("h-1"), user_says("q"), audio(), go_away(30),
        audio(), agent_says("rest of the answer"), turn_complete(),
    ])  # fmt: skip
    connect = FakeConnect(first, FakeLiveSession())
    mgr, sink, _ = await make(connect)
    task = asyncio.create_task(mgr.run())
    await until(lambda: len(connect.configs) == 2)
    await finish(mgr, task)
    assert len(sink.audio) == 2  # the reply was not cut
    assert connect.handles == [None, "h-1"]


async def test_go_away_deadline_forces_the_resume():
    first = FakeLiveSession([resumption("h-1"), user_says("q"), audio(), go_away(0)])
    connect = FakeConnect(first, FakeLiveSession())
    mgr, _, _ = await make(connect)
    task = asyncio.create_task(mgr.run())
    await until(lambda: len(connect.configs) == 2)  # model still "speaking", deadline hit
    await finish(mgr, task)
    assert connect.handles == [None, "h-1"]


async def test_1006_reconnects_with_the_handle_and_tells_the_client():
    first = FakeLiveSession([resumption("h-5"), LiveClosed(1006)])
    second = FakeLiveSession([user_says("back"), audio(), turn_complete()])
    connect = FakeConnect(first, second)
    mgr, sink, _ = await make(connect)
    task = asyncio.create_task(mgr.run())
    await until(lambda: sink.of("turn_complete"))
    await finish(mgr, task)
    assert connect.handles == [None, "h-5"]
    assert [e.attempt for e in sink.of("reconnecting")] == [1]


async def test_audio_queued_during_a_reconnect_is_dropped_as_stale():
    first = FakeLiveSession([LiveClosed(1006)])
    second = FakeLiveSession()
    mgr, _, _ = await make(FakeConnect(first, second))
    for _ in range(5):
        mgr.push_audio(b"\x00" * 640)
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 2)
    await finish(mgr, task)
    assert second.sent_audio == [] and mgr.dropped_frames >= 5


async def test_an_open_spoken_turn_is_replayed_as_text_after_a_drop():
    """The V01 stall: the link died mid-turn and the resumed session waited forever."""
    first = FakeLiveSession([
        WaitFor(lambda s: len(s.sent_audio) >= 1),
        user_says("ONT la LOS red light, "), user_says("enna pannanum?"),
        agent_says("Fibre end-a "), LiveClosed(1006),
    ])  # fmt: skip
    second = FakeLiveSession([
        WaitFor(lambda s: len(s.sent_text) >= 1),
        agent_says("drop cable power check pannunga."), audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, _ = await make(FakeConnect(first, second))
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 1)
    mgr.push_audio(b"\x00" * 640)
    await until(lambda: sink.of("turn_complete"))
    await finish(mgr, task)
    assert second.sent_text == ["ONT la LOS red light, enna pannanum?"]
    assert mgr.replayed_turns == 1 and [e.attempt for e in sink.of("reconnecting")] == [1]
    users = [e for e in sink.of("transcript") if e.role == "user" and e.final]
    assert len(users) == 1 and users[0].turn_id == 1  # no second turn for the replay
    agent = [e for e in sink.of("transcript") if e.role == "agent" and e.final]
    assert agent[-1].text == "drop cable power check pannunga."  # the cut reply is not glued on
    assert sink.of("turn_complete")[0].turn_id == 1


async def test_an_open_typed_turn_is_replayed_once():
    first = FakeLiveSession([WaitFor(lambda s: s.sent_text == ["SVC-88107"]), LiveClosed(1006)])
    second = FakeLiveSession([WaitFor(lambda s: len(s.sent_text) >= 1), audio(), turn_complete()])
    mgr, sink, _ = await make(FakeConnect(first, second))
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 1)
    await mgr.push_text("SVC-88107")
    await until(lambda: sink.of("turn_complete"))
    await finish(mgr, task)
    assert second.sent_text == ["SVC-88107"]


async def test_text_typed_during_the_gap_is_sent_once_and_not_doubled_by_the_replay():
    first = FakeLiveSession([WaitFor(lambda s: s.sent_text == ["first"]), LiveClosed(1006)])
    second = FakeLiveSession([WaitFor(lambda s: len(s.sent_text) >= 1), audio(), turn_complete()])
    mgr, sink, _ = await make(FakeConnect(first, second))
    mgr.backoff_s = (0.3, 0.3, 0.3)
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 1)
    await mgr.push_text("first")
    await until(lambda: sink.of("reconnecting"))
    await mgr.push_text("SVC-88107")  # typed while the link is down: queued, now the open turn
    await until(lambda: sink.of("turn_complete"))
    await finish(mgr, task)
    assert second.sent_text == ["SVC-88107"] and mgr.replayed_turns == 0


async def test_a_completed_turn_is_not_replayed():
    first = FakeLiveSession([
        WaitFor(lambda s: len(s.sent_audio) >= 1),
        user_says("hello"), agent_says("hi"), audio(), turn_complete(), LiveClosed(1006),
    ])  # fmt: skip
    second = FakeLiveSession()
    mgr, _, _ = await make(FakeConnect(first, second))
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 1)
    mgr.push_audio(b"\x00" * 640)
    await until(lambda: mgr.connects == 2)
    await finish(mgr, task)
    assert second.sent_text == [] and mgr.replayed_turns == 0


async def test_reconnect_attempts_are_bounded():
    connect = FakeConnect(LiveClosed(1006), LiveClosed(1006), LiveClosed(1006), LiveClosed(1006))
    mgr, sink, _ = await make(connect)
    with pytest.raises(LiveFatal):
        await asyncio.wait_for(mgr.run(), 3)
    assert [e.attempt for e in sink.of("reconnecting")] == [1, 2, 3]
    assert sink.of("error")[0].code == "upstream_unavailable"


async def test_non_transient_errors_are_fatal():
    live = FakeLiveSession([LiveClosed(1008)])  # policy violation, e.g. a bad model ID
    mgr, sink, _ = await make(FakeConnect(live))
    with pytest.raises(LiveFatal):
        await asyncio.wait_for(mgr.run(), 3)
    assert sink.of("error")[0].code == "upstream" and not sink.of("reconnecting")


def test_helpers():
    assert duration_ms("50s") == 50000 and duration_ms("1.5s") == 1500 and duration_ms(None) is None
    assert is_reconnectable(LiveClosed(1006)) and is_reconnectable(ConnectionResetError())
    assert not is_reconnectable(LiveClosed(1008)) and not is_reconnectable(ValueError())


async def test_the_read_back_is_judged_once_per_user_turn_against_the_latest_proposal():
    """Decision 48: speech across model turns counts; a superseded proposal does not."""

    class ProposeDispatcher:
        async def handle(self, name, args, ctx):  # noqa: ANN001, ANN201
            ctx.readbacks.append(args["readback"])
            return {"confirmation_id": "ca_AAAAAAAAAAAA"}

    old = "Set the Wi-Fi of SVC-88112 to the 5 GHz band. Confirm?"
    new = "Move the Wi-Fi of SVC-88112 to 2.4 GHz channel 1. Confirm?"
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["fix pannunga"]),
        tool_call("propose_remote_fix", "fc-1", readback=old),
        tool_call("propose_remote_fix", "fc-2", readback=new),  # replaces the first card
        WaitFor(lambda s: len(s.tool_responses) == 2),
        agent_says("Channel 6 congested. "), audio(), turn_complete(),  # model turn 1
        agent_says(new), audio(), turn_complete(),  # model turn 2: the verbatim read-back
        WaitFor(lambda s: len(s.sent_text) == 2), agent_says("Seri."), audio(), turn_complete(),
    ])  # fmt: skip
    mgr, sink, _ = await make(FakeConnect(live), dispatcher=ProposeDispatcher())
    task = asyncio.create_task(mgr.run())
    await until(lambda: mgr.connects == 1)
    await mgr.push_text("fix pannunga")
    await until(lambda: len(sink.of("turn_complete")) == 2)
    assert mgr.readback_checks == []  # not judged mid-turn
    await mgr.push_text("sari")  # the next user turn starts → judge the last one
    await until(lambda: len(sink.of("turn_complete")) == 3)
    await finish(mgr, task)
    (check,) = mgr.readback_checks
    assert check.matched, check


# ------------------------------------------------------------------ repeated read-only calls
class CountingDiagnostics:
    """run_diagnostics returns the run number (a stand-in for line state)."""

    def __init__(self) -> None:
        self.runs = 0

    async def handle(self, name, args, ctx):  # noqa: ANN001
        self.runs += 1
        return {"tool": name, "run": self.runs}


async def test_a_repeated_read_only_call_is_answered_from_the_first_and_a_commit_resets_it():
    from kural.shared.models import ActionUpdateMsg

    committed = []
    live = FakeLiveSession(
        [
            user_says("88107"),
            tool_call("run_diagnostics", "fc-1", service_id="SVC-88107", scope="line"),
            WaitFor(lambda s: len(s.tool_responses) >= 1),
            tool_call("run_diagnostics", "fc-2", service_id="SVC-88107", scope="line"),
            WaitFor(lambda s: len(s.tool_responses) >= 2),
            WaitFor(lambda s: bool(committed)),  # e.g. a remote fix confirmed by the button
            tool_call("run_diagnostics", "fc-3", service_id="SVC-88107", scope="line"),
        ]
    )
    diag = CountingDiagnostics()
    mgr, sink, _ = await make(FakeConnect(live), diag)
    task = asyncio.create_task(mgr.run())
    await until(lambda: len(live.tool_responses) >= 2)
    await mgr._send(
        ActionUpdateMsg(confirmation_id="ca_1", action_type="remote_fix", status="committed")
    )
    committed.append(True)
    await until(lambda: len(live.tool_responses) >= 3)
    await finish(mgr, task)
    first, repeat, after_fix = (r.response for r in live.tool_responses)
    assert diag.runs == 2  # the repeat did not run again; the post-commit call did
    assert first == {"tool": "run_diagnostics", "run": 1}
    assert repeat["run"] == 1 and repeat["duplicate_call"] is True
    assert after_fix == {"tool": "run_diagnostics", "run": 2}  # fresh, not the pre-fix result
