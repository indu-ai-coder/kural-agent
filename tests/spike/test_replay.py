"""Replay turn recorder and session config, driven by fake Live server messages."""

from __future__ import annotations

import time

import pytest
from google.genai import types
from replay import Clip, TurnRecorder, conditions, list_clips, result_row
from session import SessionEnded, Variant, build_config

from kural.shared.config import Settings


class FakeSession:
    """Records tool responses the recorder sends back."""

    def __init__(self) -> None:
        self.tool_responses: list[list[types.FunctionResponse]] = []

    async def send_tool_response(self, function_responses):  # noqa: ANN001
        self.tool_responses.append(function_responses)


def audio_msg() -> types.LiveServerMessage:
    part = types.Part(inline_data=types.Blob(data=bytes(960), mime_type="audio/pcm"))
    return types.LiveServerMessage(
        server_content=types.LiveServerContent(model_turn=types.Content(parts=[part]))
    )


def content_msg(**kwargs) -> types.LiveServerMessage:
    return types.LiveServerMessage(server_content=types.LiveServerContent(**kwargs))


def text(t: str) -> types.Transcription:
    return types.Transcription(text=t)


def clip() -> Clip:
    return Clip("06_tanglish", [bytes(640)] * 10, speech_start=1, speech_end=7)


async def test_false_start_before_speech_end_is_counted_and_discarded():
    rec = TurnRecorder(FakeSession())
    await rec.handle(audio_msg())  # server answered during a mid-sentence pause
    await rec.handle(content_msg(output_transcription=text("Oru")))
    await rec.handle(content_msg(interrupted=True))
    rec.speech_end_t = time.perf_counter()
    await rec.handle(content_msg(input_transcription=text("ONT la LOS")))
    await rec.handle(audio_msg())
    await rec.handle(content_msg(output_transcription=text("SOP padi")))
    await rec.handle(content_msg(turn_complete=True))

    assert rec.false_starts == 1
    assert rec.agent_text == ["SOP padi"]
    assert len(rec.audio) == 960
    assert rec.reply_start_t is not None and rec.reply_start_t >= rec.speech_end_t
    row = result_row(rec, clip(), {"clip": "06_tanglish"})
    assert row["user_transcript"] == "ONT la LOS"
    assert row["false_starts"] == 1
    assert row["speech_end_ms"] == 160
    assert row["ttfa_ms"] >= 0


async def test_finished_waits_for_settle_time():
    rec = TurnRecorder(FakeSession())
    rec.speech_end_t = time.perf_counter()
    await rec.handle(audio_msg())
    await rec.handle(content_msg(turn_complete=True))
    assert not rec.finished(time.perf_counter())
    assert rec.finished(time.perf_counter() + 1.0)


async def test_turn_complete_without_audio_does_not_finish():
    rec = TurnRecorder(FakeSession())
    rec.speech_end_t = time.perf_counter()
    await rec.handle(content_msg(turn_complete=True))
    assert not rec.finished(time.perf_counter() + 5)


async def test_tool_call_is_answered_and_timed():
    session = FakeSession()
    rec = TurnRecorder(session, tool_handler=lambda call: {"results": [], "q": call.args["q"]})
    rec.speech_end_t = time.perf_counter()
    await rec.handle(audio_msg())  # filler "one moment"
    call = types.FunctionCall(id="c1", name="search_knowledge", args={"q": "LOS"})
    await rec.handle(
        types.LiveServerMessage(tool_call=types.LiveServerToolCall(function_calls=[call]))
    )
    await rec.handle(audio_msg())  # answer after the tool response
    await rec.handle(content_msg(turn_complete=True))

    assert rec.tool_calls == [{"name": "search_knowledge", "args": {"q": "LOS"}}]
    (responses,) = session.tool_responses
    assert responses[0].id == "c1" and responses[0].response == {"results": [], "q": "LOS"}
    assert rec.post_tool_audio_t is not None and rec.post_tool_audio_t >= rec.tool_sent_t
    row = result_row(rec, clip(), {})
    assert '"search_knowledge"' in row["tool_calls"]
    assert row["post_tool_ttfa_ms"] >= 0


async def test_tool_call_without_handler_gets_error_response():
    session = FakeSession()
    rec = TurnRecorder(session)
    call = types.FunctionCall(id="c2", name="get_service", args={})
    await rec.handle(
        types.LiveServerMessage(tool_call=types.LiveServerToolCall(function_calls=[call]))
    )
    assert "error" in session.tool_responses[0][0].response


async def test_go_away_ends_the_session():
    rec = TurnRecorder(FakeSession())
    with pytest.raises(SessionEnded):
        await rec.handle(types.LiveServerMessage(go_away=types.LiveServerGoAway(time_left="5s")))


def test_list_clips_skips_noise_and_filters(tmp_path):
    for name in ("01_ta.wav", "06_tanglish.wav", "noise_street.wav", "notes.txt"):
        (tmp_path / name).write_bytes(b"")
    assert [p.stem for p in list_clips(tmp_path, None, None)] == ["01_ta", "06_tanglish"]
    assert [p.stem for p in list_clips(tmp_path, None, ["06_tanglish"])] == ["06_tanglish"]
    with pytest.raises(SystemExit):
        list_clips(tmp_path, None, ["99_xx"])


def test_conditions_quiet_only_without_noise():
    assert conditions(None, 10.0) == [("none", None, None)]


def test_variant_tag():
    assert Variant().tag() == "default"
    tag = Variant(silence_ms=300, end_sensitivity="high", thinking_budget=0).tag()
    assert tag == "sil300-endhigh-think0"


def test_build_config_applies_variant():
    settings = Settings(_env_file=None, vad_silence_ms=500)
    cfg = build_config(settings)
    vad = cfg.realtime_input_config.automatic_activity_detection
    assert vad.silence_duration_ms == 500
    assert vad.end_of_speech_sensitivity is None and cfg.thinking_config is None and not cfg.tools

    tool = types.Tool(function_declarations=[types.FunctionDeclaration(name="x")])
    cfg = build_config(
        settings, Variant(silence_ms=300, end_sensitivity="low", thinking_budget=0, tools=[tool])
    )
    vad = cfg.realtime_input_config.automatic_activity_detection
    assert vad.silence_duration_ms == 300
    assert vad.end_of_speech_sensitivity == types.EndSensitivity.END_SENSITIVITY_LOW
    assert cfg.thinking_config.thinking_budget == 0
    assert cfg.tools == [tool]
    assert cfg.output_audio_transcription is not None


async def test_post_tool_ttfa_is_measured_from_the_last_tool_response():
    session = FakeSession()
    rec = TurnRecorder(session, tool_handler=lambda call: {"results": []})
    rec.speech_end_t = time.perf_counter()

    def tool_msg(call_id: str) -> types.LiveServerMessage:
        call = types.FunctionCall(id=call_id, name="search_knowledge", args={})
        return types.LiveServerMessage(tool_call=types.LiveServerToolCall(function_calls=[call]))

    await rec.handle(tool_msg("a"))
    await rec.handle(audio_msg())
    first_response_t = rec.tool_sent_t
    await rec.handle(tool_msg("b"))  # second search in the same turn
    assert rec.post_tool_audio_t is None and rec.tool_sent_t >= first_response_t
    await rec.handle(audio_msg())
    assert rec.post_tool_audio_t >= rec.tool_sent_t
    assert result_row(rec, clip(), {})["post_tool_ttfa_ms"] >= 0
