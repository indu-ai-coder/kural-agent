"""FakeLiveSession: a scripted Gemini Live server for relay tests (no real API calls).

A script is a list of steps:
- a `types.LiveServerMessage` → yielded by `receive()` (receive() ends after a turn_complete,
  like the real SDK, so the relay must keep calling it);
- `WaitFor(predicate)` → pause until predicate(session) is true (e.g. "3 audio frames sent");
- an exception instance → raised from `receive()` (e.g. a 1006 close);
When the script runs out, `receive()` idles until the test ends.
"""

from __future__ import annotations

import asyncio
import contextlib
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from google.genai import types


@dataclass
class WaitFor:
    predicate: Callable[[FakeLiveSession], bool]
    timeout_s: float = 5.0


class LiveClosed(Exception):
    """Mimics google.genai APIError for a closed Live socket (has `.code`)."""

    def __init__(self, code: int) -> None:
        super().__init__(f"live socket closed {code}")
        self.code = code


@dataclass
class FakeLiveSession:
    script: list[Any] = field(default_factory=list)
    sent_audio: list[bytes] = field(default_factory=list)
    sent_text: list[str] = field(default_factory=list)
    tool_responses: list[types.FunctionResponse] = field(default_factory=list)
    tool_batches: list[list[str]] = field(default_factory=list)  # call ids per send_tool_response

    async def send_realtime_input(self, *, audio=None, text=None, **_: Any) -> None:  # noqa: ANN001
        if audio is not None:
            assert audio.mime_type == "audio/pcm;rate=16000"
            self.sent_audio.append(audio.data)
        if text is not None:
            self.sent_text.append(text)

    async def send_tool_response(self, *, function_responses) -> None:  # noqa: ANN001
        self.tool_responses.extend(function_responses)
        self.tool_batches.append([r.id for r in function_responses])

    async def receive(self):  # noqa: ANN201
        while self.script:
            step = self.script.pop(0)
            if isinstance(step, WaitFor):
                await _wait(lambda step=step: step.predicate(self), step.timeout_s)
                continue
            if isinstance(step, BaseException):
                raise step
            yield step
            if step.server_content and step.server_content.turn_complete:
                return
        await asyncio.Event().wait()  # idle, like a quiet Live session


async def _wait(predicate: Callable[[], bool], timeout_s: float) -> None:
    async def poll() -> None:
        while not predicate():
            await asyncio.sleep(0.01)

    await asyncio.wait_for(poll(), timeout_s)


class FakeConnect:
    """`connect(model, config)` returning the given sessions in order; records configs."""

    def __init__(self, *sessions: FakeLiveSession | BaseException) -> None:
        self.sessions = list(sessions)
        self.configs: list[types.LiveConnectConfig] = []

    def __call__(self, model: str, config: types.LiveConnectConfig):  # noqa: ANN204
        self.configs.append(config)
        nxt = self.sessions.pop(0) if self.sessions else FakeLiveSession()
        return _ctx(nxt)

    @property
    def handles(self) -> list[str | None]:
        return [c.session_resumption.handle if c.session_resumption else None for c in self.configs]


@contextlib.asynccontextmanager
async def _ctx(item: FakeLiveSession | BaseException):  # noqa: ANN202
    if isinstance(item, BaseException):
        raise item
    yield item


# ------------------------------------------------------------------ message builders
def audio(data: bytes = b"\x01\x00" * 480) -> types.LiveServerMessage:
    part = types.Part(inline_data=types.Blob(data=data, mime_type="audio/pcm;rate=24000"))
    return content(model_turn=types.Content(role="model", parts=[part]))


def content(**kwargs: Any) -> types.LiveServerMessage:
    return types.LiveServerMessage(server_content=types.LiveServerContent(**kwargs))


def user_says(text: str) -> types.LiveServerMessage:
    return content(input_transcription=types.Transcription(text=text))


def agent_says(text: str) -> types.LiveServerMessage:
    return content(output_transcription=types.Transcription(text=text))


def turn_complete() -> types.LiveServerMessage:
    return content(turn_complete=True)


def interrupted() -> types.LiveServerMessage:
    return content(interrupted=True)


def tool_call(name: str, call_id: str, **args: Any) -> types.LiveServerMessage:
    call = types.FunctionCall(id=call_id, name=name, args=args)
    return types.LiveServerMessage(tool_call=types.LiveServerToolCall(function_calls=[call]))


def tool_calls(*calls: tuple[str, str, dict[str, Any]]) -> types.LiveServerMessage:
    """One tool_call message carrying several function calls (name, id, args), as Gemini sends."""
    fcs = [types.FunctionCall(id=cid, name=name, args=args) for name, cid, args in calls]
    return types.LiveServerMessage(tool_call=types.LiveServerToolCall(function_calls=fcs))


def resumption(handle: str) -> types.LiveServerMessage:
    update = types.LiveServerSessionResumptionUpdate(new_handle=handle, resumable=True)
    return types.LiveServerMessage(session_resumption_update=update)


def go_away(seconds: float = 30) -> types.LiveServerMessage:
    return types.LiveServerMessage(go_away=types.LiveServerGoAway(time_left=f"{seconds}s"))
