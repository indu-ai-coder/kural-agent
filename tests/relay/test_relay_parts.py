"""Small relay parts: language tag (§6), tool loading, auth helpers, session store."""

from __future__ import annotations

import pytest

from kural.relay.auth import AuthError, FirebaseVerifier, origin_allowed, uid_hash
from kural.relay.lang_tag import tag
from kural.relay.session_store import MemorySessionStore
from kural.relay.tools import StubDispatcher, TurnContext, load_declarations, tool_name
from kural.shared.config import Settings
from kural.shared.models import SessionDoc


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("டிடிஎச்ல E-48 வருது", "ta"),
        ("ONT-ல LOS red light, customer offline, என்ன பண்ணணும்?", "tanglish"),
        ("ONT la LOS red light, enna pannanum?", "tanglish"),
        ("The mesh node shows an amber light.", "en"),
        ("SVC-88107 1234", "en"),
        ("", None),
        ("   ", None),
        ("123 456", None),
    ],
)
def test_lang_tag(text, expected):
    assert tag(text) == expected


def test_tools_come_from_the_contract_and_stretch_is_optional():
    names = {d.name for d in load_declarations(Settings(_env_file=None))[0].function_declarations}
    assert {"search_knowledge", "get_service", "run_diagnostics", "confirm_action"} <= names
    assert "capture_field_note" not in names
    stretch = load_declarations(Settings(_env_file=None, enable_field_notes=True))
    assert "capture_field_note" in {d.name for d in stretch[0].function_declarations}


def test_tool_name_and_stub():
    assert tool_name("default_api:get_service") == tool_name("get_service") == "get_service"
    assert tool_name(None) == ""


async def test_stub_dispatcher():
    out = await StubDispatcher().handle("get_service", {}, TurnContext("s", 1, "u"))
    assert out["error"] == "not_implemented"


def test_origin_and_uid_hash():
    allowed = ["http://localhost:5173", "https://kural.web.app/"]
    assert origin_allowed("https://kural.web.app", allowed)
    assert origin_allowed(None, allowed)  # non-browser client; the token is still required
    assert not origin_allowed("https://evil.example", allowed)
    assert uid_hash("abc") == uid_hash("abc") and len(uid_hash("abc")) == 12
    assert uid_hash("abc") != uid_hash("abd")


async def test_firebase_verifier_rejects_garbage_without_network():
    verifier = FirebaseVerifier(Settings(_env_file=None, firebase_project_id="demo-kural"))
    with pytest.raises(AuthError):
        await verifier.verify("not-a-jwt")
    with pytest.raises(AuthError):
        await verifier.verify("")


async def test_memory_session_store():
    store = MemorySessionStore()
    await store.create(
        SessionDoc(session_id="s", uid_hash="u", model_id="m", started_at="2026-12-02T00:00:00Z")
    )
    await store.set_handle("s", "h1")
    await store.close("s", 3, {"ta": 2})
    doc = store.docs["s"]
    assert doc["resume_handle"] == "h1" and doc["turns"] == 3 and doc["lang_counts"] == {"ta": 2}
    assert doc["ended_at"] is not None
