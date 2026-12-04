"""Headless relay client for live tests and the voice eval (T22): typed turns, events per turn.

A turn ends at `turn_complete` once every tool call it started has finished, so a short
acknowledgement before a tool result does not end it early.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from typing import Any

import httpx
import websockets


@dataclass
class TurnLog:
    """What the relay sent back for one typed user turn."""

    sent: str
    agent: list[str] = field(default_factory=list)  # final agent transcripts
    actions: list[dict[str, Any]] = field(default_factory=list)  # action_update events
    tools: list[str] = field(default_factory=list)  # tool names that finished

    @property
    def spoken(self) -> str:
        return " ".join(self.agent)

    def readbacks(self) -> list[str]:
        return [a["readback_text"] for a in self.actions if a.get("readback_text")]


def emulator_token(host: str) -> str:
    """Anonymous sign-up on the Firebase Auth emulator → ID token (local runs only)."""
    url = f"http://{host}/identitytoolkit.googleapis.com/v1/accounts:signUp?key=local-emulator"
    resp = httpx.post(url, json={"returnSecureToken": True}, timeout=10)
    resp.raise_for_status()
    return resp.json()["idToken"]


async def run_typed_dialogue(
    url: str, token: str, texts: list[str], timeout_s: float = 150.0
) -> list[TurnLog]:
    """Send each text as a user turn after the previous turn ends; return one log per turn."""
    logs: list[TurnLog] = []
    async with websockets.connect(url, max_size=None) as ws:
        await ws.send(json.dumps({"type": "start", "id_token": token, "resume_handle": None}))
        await _until_ready(ws, timeout_s)
        for text in texts:
            log = TurnLog(sent=text)
            await ws.send(json.dumps({"type": "text", "text": text}))
            await asyncio.wait_for(_collect_turn(ws, log), timeout_s)
            logs.append(log)
        await ws.send(json.dumps({"type": "stop"}))
    return logs


GRACE_S = 4.0  # after turn_complete, wait this long for the model to continue (tool results)


async def _more_within(ws: Any, log: TurnLog, grace_s: float) -> bool:
    """True if the model continues within `grace_s` (audio, speech, a tool or an action).

    Housekeeping events (resume_update, latency) don't count: the relay sends them on its
    own schedule, and counting them kept a finished turn open forever.
    """
    loop = asyncio.get_running_loop()
    deadline = loop.time() + grace_s
    while (left := deadline - loop.time()) > 0:
        try:
            message = await asyncio.wait_for(ws.recv(), left)
        except TimeoutError:
            return False
        if isinstance(message, bytes):
            return True
        event = json.loads(message)
        if event["type"] == "transcript" and event["role"] == "agent" and event["final"]:
            log.agent.append(event["text"])
            return True
        if event["type"] == "action_update":
            log.actions.append(event)
            return True
        if event["type"] in ("tool", "transcript"):
            return True
    return False


async def _until_ready(ws: Any, timeout_s: float) -> None:
    async def wait() -> None:
        async for message in ws:
            if isinstance(message, str) and json.loads(message)["type"] == "ready":
                return

    await asyncio.wait_for(wait(), timeout_s)


async def _collect_turn(ws: Any, log: TurnLog) -> None:
    open_tools = 0
    async for message in ws:
        if isinstance(message, bytes):
            continue
        event = json.loads(message)
        kind = event["type"]
        if kind == "transcript" and event["role"] == "agent" and event["final"]:
            log.agent.append(event["text"])
        elif kind == "action_update":
            log.actions.append(event)
        elif kind == "tool":
            open_tools += 1 if event["status"] == "started" else -1
            if event["status"] != "started":
                log.tools.append(event["name"])
        elif kind == "turn_complete" and open_tools <= 0 and log.agent:
            if not await _more_within(ws, log, GRACE_S):
                return
        elif kind == "error":
            raise RuntimeError(f"relay error: {event}")
