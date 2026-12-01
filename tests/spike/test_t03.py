"""T03: search_knowledge declaration + canned S01 results, barge-in timing helpers."""

from __future__ import annotations

import pytest
from bargein import BargeState, barge_due, make_interrupt_hook
from canned import (
    S01_CHUNKS,
    handle_tool_call,
    load_declarations,
    search_knowledge,
    tool_name,
)
from google.genai import types
from helpers import PcmBuffer
from replay import TurnRecorder

from kural.shared.models import SearchKnowledgeResult


def test_declaration_comes_from_contract():
    (tool,) = load_declarations()
    (decl,) = tool.function_declarations
    assert decl.name == "search_knowledge"
    assert decl.parameters.required == ["query_original", "query_en"]
    assert "query_en" in decl.parameters.properties


def test_canned_results_cover_the_s01_sources_and_match_the_contract():
    result = search_knowledge(
        {
            "query_original": "ONT la LOS red light",
            "query_en": "FTTH ONT LOS",
            "service_id": "SVC-88107",
        }
    )
    parsed = SearchKnowledgeResult.model_validate(result)
    assert [r.chunk_id.split("#")[0] for r in parsed.results] == [
        "SOP-FTTH-07",
        "CHAT-20261118-NOC",
        "TKT-5521",
    ]
    assert {r.lang for r in parsed.results} == {"en", "ta"}  # cross-language on purpose
    assert parsed.results[0].safety_critical
    assert "note" not in result


def test_canned_chunks_hold_the_scenario_facts():
    text = " ".join(c.snippet for c in S01_CHUNKS)
    for fact in ("-27 dBm", "-30 dBm", "CAB-C14", "22:40", "1x8 splitter", "2 h outage"):
        assert fact in text


def test_invalid_args_return_an_error_not_an_exception():
    result = search_knowledge({"query_original": "x"})  # query_en missing
    assert result["error"] == "invalid arguments"


def test_unknown_tool_returns_error():
    call = types.FunctionCall(id="1", name="run_diagnostics", args={"service_id": "SVC-88107"})
    assert "not available" in handle_tool_call(call)["error"]


def test_handler_dispatches_search_knowledge():
    call = types.FunctionCall(
        id="1", name="search_knowledge", args={"query_original": "a", "query_en": "b"}
    )
    assert len(handle_tool_call(call)["results"]) == 3


class _Session:
    async def send_tool_response(self, function_responses):  # noqa: ANN001
        pass


def test_barge_due_waits_for_post_tool_audio():
    rec = TurnRecorder(_Session())
    assert not barge_due(rec, 1.5, 100.0)  # question still playing
    rec.speech_end_t, rec.reply_start_t = 10.0, 11.0
    assert not barge_due(rec, 1.5, 12.0)
    assert barge_due(rec, 1.5, 12.5)
    rec.tool_calls = [{"name": "search_knowledge", "args": {}}]
    assert not barge_due(rec, 1.5, 12.5)  # filler only; wait for the real answer
    rec.post_tool_audio_t = 14.0
    assert barge_due(rec, 1.5, 15.6)


def test_interrupt_hook_ignores_false_starts_and_flushes_once():
    state, buffer = BargeState(), PcmBuffer(24_000)
    hook = make_interrupt_hook(state, buffer)
    buffer.write(bytes(48_000))
    hook(5.0)  # before the barge-in: a false start inside the question
    assert state.interrupted_t is None and buffer.queued_ms == 1000

    state.barge_start_t = 6.0
    hook(7.0)
    assert state.interrupted_t == 7.0
    assert state.queued_ms == 1000 and state.dropped_ms == 1000
    assert buffer.queued_ms == 0 and state.clear_ms is not None

    buffer.write(bytes(4800))
    hook(8.0)  # later interrupts don't overwrite the measurement
    assert state.interrupted_t == 7.0 and buffer.queued_ms == 100


@pytest.mark.parametrize(
    ("raw", "name"),
    [
        ("search_knowledge", "search_knowledge"),
        ("default_api:search_knowledge", "search_knowledge"),
        ("thendral_connect:get_open_requests", "get_open_requests"),
        ("thinker:get_service", "get_service"),
        (None, ""),
    ],
)
def test_tool_name_strips_any_namespace(raw, name):
    assert tool_name(raw) == name


def test_default_api_prefix_is_stripped():
    call = types.FunctionCall(
        id="1",
        name="default_api:search_knowledge",
        args={"query_original": "a", "query_en": "b"},
    )
    assert len(handle_tool_call(call)["results"]) == 3


def test_variant_tag_marks_tools():
    from session import Variant

    assert Variant(tools=load_declarations()).tag() == "tools"
    assert Variant(thinking_budget=0, tools=load_declarations()).tag() == "think0-tools"
