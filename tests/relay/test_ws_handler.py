"""WS /ws protocol end to end through the FastAPI app, with fake auth and FakeLiveSession."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from google.genai import types
from starlette.websockets import WebSocketDisconnect

from kural.relay import ws_handler
from kural.relay.auth import AuthError, AuthUser
from kural.relay.main import app
from kural.relay.session_store import MemorySessionStore
from kural.relay.tools import StubDispatcher
from kural.relay.ws_handler import RelayDeps
from kural.shared.config import Settings
from tests.fakes.fake_live import (
    FakeConnect,
    FakeLiveSession,
    LiveClosed,
    WaitFor,
    audio,
    interrupted,
    tool_call,
    turn_complete,
    user_says,
)

ORIGIN = "http://localhost:5173"
START = json.dumps({"type": "start", "id_token": "good", "resume_handle": None})


class FakeVerifier:
    async def verify(self, id_token: str) -> AuthUser:
        if id_token != "good":
            raise AuthError("bad")
        return AuthUser("uidhash00001")


@pytest.fixture
def relay():
    def setup(*sessions):  # noqa: ANN001, ANN202
        store = MemorySessionStore()
        connect = FakeConnect(*sessions)
        app.state.deps = RelayDeps(
            settings=Settings(
                _env_file=None, allowed_origins=ORIGIN, live_model_id="gemini-3.8-live"
            ),  # noqa: E501
            verifier=FakeVerifier(),
            store=store,
            connect=connect,
            build_config=lambda h: types.LiveConnectConfig(
                session_resumption=types.SessionResumptionConfig(handle=h)
            ),
            dispatcher=StubDispatcher(),
        )
        return TestClient(app), store, connect

    yield setup
    del app.state.deps


def close_cleanly(ws) -> int:  # noqa: ANN001
    """End like a real client: `stop`, then drain until the server closes; returns the code."""
    ws.send_text(json.dumps({"type": "stop"}))
    for _ in range(200):
        try:
            message = ws.receive()  # TestClient returns the close frame instead of raising
        except WebSocketDisconnect as closed:
            return closed.code
        if message.get("type") == "websocket.close":
            return message["code"]
    raise AssertionError("server never closed the socket")


def receive_until(ws, kind: str, limit: int = 50) -> list[dict]:  # noqa: ANN001
    """Collect JSON events (skipping binary frames) up to and including `kind`."""
    seen = []
    for _ in range(limit):
        message = ws.receive()
        if message.get("text"):
            event = json.loads(message["text"])
            seen.append(event)
            if event["type"] == kind:
                return seen
    raise AssertionError(f"no {kind} in {seen}")


def test_start_then_ready_and_session_doc(relay):
    client, store, _ = relay(FakeLiveSession())
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(START)
        ready = ws.receive_json()
        ws.send_text(json.dumps({"type": "stop"}))
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert ready["type"] == "ready" and ready["model_id"] == "gemini-3.8-live"
    assert ready["backends"] == {"sr": "mock", "stock": "mock", "netops": "mock"}
    assert closed.value.code == 4000
    doc = store.docs[ready["session_id"]]
    assert doc["uid_hash"] == "uidhash00001" and doc["ended_at"] is not None


def test_audio_up_model_audio_down_interrupt_and_tool_answer(relay):
    live = FakeLiveSession([
        WaitFor(lambda s: len(s.sent_audio) >= 2),
        user_says("88107 LOS"), tool_call("default_api:get_service", "fc-42", service_id="SVC-88107"),  # noqa: E501
        audio(b"\x02\x00" * 240), interrupted(), turn_complete(),
    ])  # fmt: skip
    client, _, _ = relay(live)
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(START)
        assert ws.receive_json()["type"] == "ready"
        ws.send_bytes(b"\x00" * 640)
        ws.send_bytes(b"\x00" * 640)
        frames, events = [], []
        for _ in range(30):
            message = ws.receive()
            if message.get("bytes"):
                frames.append(message["bytes"])
            elif message.get("text"):
                events.append(json.loads(message["text"]))
                if events[-1]["type"] == "turn_complete":
                    break
        assert close_cleanly(ws) == 4000
    assert len(live.sent_audio) == 2 and frames == [b"\x02\x00" * 240]
    kinds = [e["type"] for e in events]
    assert "interrupted" in kinds and kinds[-1] == "turn_complete"
    assert live.tool_responses[0].id == "fc-42"
    assert {"type": "tool", "turn_id": 1, "name": "get_service", "status": "started"} in events


def test_typed_text_reaches_live(relay):
    live = FakeLiveSession([WaitFor(lambda s: s.sent_text), audio(), turn_complete()])
    client, _, _ = relay(live)
    with client.websocket_connect("/ws") as ws:  # non-browser client: no Origin header
        ws.send_text(START)
        ws.receive_json()
        ws.send_text(json.dumps({"type": "text", "text": "SVC-88107 enna status?"}))
        events = receive_until(ws, "turn_complete")
        assert close_cleanly(ws) == 4000
    assert live.sent_text == ["SVC-88107 enna status?"]
    user = next(e for e in events if e["type"] == "transcript")
    assert user["final"] and user["lang"] == "tanglish" and user["turn_id"] == 1


def test_bad_token_closes_4401_and_never_opens_live(relay):
    client, store, connect = relay(FakeLiveSession())
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(json.dumps({"type": "start", "id_token": "forged"}))
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4401 and connect.configs == [] and store.docs == {}


def test_origin_rejected_closes_4401(relay):
    client, _, connect = relay(FakeLiveSession())
    with client.websocket_connect("/ws", headers={"origin": "https://evil.example"}) as ws:
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4401 and connect.configs == []


def test_start_timeout_closes_4408(relay, monkeypatch):
    monkeypatch.setattr(ws_handler, "START_TIMEOUT_S", 0.1)
    client, _, connect = relay(FakeLiveSession())
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4408 and connect.configs == []


def test_non_start_first_message_closes_4401(relay):
    client, _, _ = relay(FakeLiveSession())
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(json.dumps({"type": "text", "text": "hi"}))
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4401


def test_live_cannot_open_closes_4500(relay):
    client, store, _ = relay(LiveClosed(1008))
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(START)
        error = ws.receive_json()
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert error["type"] == "error" and closed.value.code == 4500
    assert all(d["ended_at"] for d in store.docs.values())


def test_dropped_live_link_reconnects_inside_one_client_socket(relay):
    first = FakeLiveSession([LiveClosed(1006)])
    second = FakeLiveSession([user_says("hello again"), audio(), turn_complete()])
    client, _, connect = relay(first, second)
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(START)
        events = receive_until(ws, "turn_complete")
        assert close_cleanly(ws) == 4000
    kinds = [e["type"] for e in events]
    assert kinds[0] == "ready" and "reconnecting" in kinds and len(connect.configs) == 2


def test_bad_control_message_gets_an_error_not_a_crash(relay):
    client, _, _ = relay(FakeLiveSession())
    with client.websocket_connect("/ws", headers={"origin": ORIGIN}) as ws:
        ws.send_text(START)
        ws.receive_json()
        ws.send_text("{not json")
        assert ws.receive_json()["code"] == "bad_message"
        ws.send_text(
            json.dumps({"type": "ui_decision", "confirmation_id": "ca_x", "decision": "confirm"})
        )  # noqa: E501
        assert ws.receive_json()["code"] == "not_implemented"
        assert close_cleanly(ws) == 4000


def test_healthz():
    client = TestClient(app)
    assert client.get("/healthz").json() == {"status": "ok"}
    assert client.get("/health").json() == {"status": "ok"}  # the Cloud Run path


def test_no_origin_is_allowed_but_still_needs_a_valid_token(relay):
    """Decision 39: a missing Origin (non-browser client) is fine; the token is not optional."""
    client, _, connect = relay(FakeLiveSession())
    with client.websocket_connect("/ws") as ws:
        ws.send_text(json.dumps({"type": "start", "id_token": "forged"}))
        with pytest.raises(WebSocketDisconnect) as closed:
            ws.receive_json()
    assert closed.value.code == 4401 and connect.configs == []


def test_ui_tap_goes_through_the_guard_and_the_model_hears_the_outcome():
    """T12: model proposes → action card → tap Confirm (ui_decision) → committed → model note."""
    from kural.relay.dispatcher import build_dispatcher
    from kural.relay.guard import ConfirmationGuard
    from kural.relay.pending_store import MemoryPendingStore
    from tests.relay.test_guard import SR_ARGS, FakeCabinets, FakeNetops, FakeSR, FakeStock, Log

    log = Log()
    sr, netops = FakeSR(log), FakeNetops(log)
    guard = ConfirmationGuard(
        store=MemoryPendingStore(), sr=sr, netops=netops, stock=FakeStock(),
        cabinets=FakeCabinets(), ttl_s=120, max_writes=5,
    )  # fmt: skip
    live = FakeLiveSession([
        WaitFor(lambda s: s.sent_text == ["SR podunga"]),
        tool_call("propose_service_request", "fc-1", **SR_ARGS),
        WaitFor(lambda s: len(s.tool_responses) == 1), audio(), turn_complete(),
        WaitFor(lambda s: len(s.sent_text) == 2), audio(), turn_complete(),
    ])  # fmt: skip
    app.state.deps = RelayDeps(
        settings=Settings(_env_file=None, allowed_origins=ORIGIN, live_model_id="m"),
        verifier=FakeVerifier(), store=MemorySessionStore(), connect=FakeConnect(live),
        build_config=lambda h: types.LiveConnectConfig(),
        dispatcher=build_dispatcher(None, sr, FakeStock(), netops, timeout_s=2, guard=guard),
        guard=guard,
    )  # fmt: skip
    try:
        with TestClient(app).websocket_connect("/ws") as ws:
            ws.send_text(START)
            ws.receive_json()
            ws.send_text(json.dumps({"type": "text", "text": "SR podunga"}))
            first = receive_until(ws, "turn_complete")
            card = next(e for e in first if e["type"] == "action_update")
            assert card["status"] == "pending" and "fibre" in card["readback_text"]
            tap = {"type": "ui_decision", "confirmation_id": card["confirmation_id"],
                   "decision": "confirm"}  # fmt: skip
            ws.send_text(json.dumps(tap))
            second = receive_until(ws, "turn_complete")
            assert close_cleanly(ws) == 4000
    finally:
        del app.state.deps
    done = next(e for e in second if e["type"] == "action_update")
    assert done["status"] == "committed" and done["external_id"] == "SR-20418"
    assert [c[0] for c in log.calls] == ["create"]  # one write, via the guard
    note = live.sent_text[1]
    assert note.startswith("(Screen action, not spoken.)") and "committed" in note
    assert "SR-20418" in note and card["confirmation_id"] in note
    assert not any(e["type"] == "transcript" and e["role"] == "user" for e in second)
