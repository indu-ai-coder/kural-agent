"""Per-turn dedupe of repeated read-only tool calls (decision 60).

The Live model sometimes issues the same read-only call twice in one turn (e.g. two identical
`run_diagnostics` 0.9 s apart) and then speaks once per result, so the engineer hears the same
answer twice. Within one user turn, a repeat of (tool, args) reuses the first call's result
(waiting for it if it is still running) and carries a "don't repeat yourself" instruction.

Safeguards: write tools are never cached; the cache is cleared whenever a write tool runs or
a write commits (its post_check has then run), so a later `run_diagnostics` after a remote fix
reads fresh line state; error results are not reused; a new turn starts with an empty cache.
"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from kural.relay.dispatcher import WRITE_TOOLS
from kural.shared import prompts

Result = dict[str, Any]


def call_key(name: str, args: dict[str, Any]) -> str:
    """Stable key for one call: tool name + arguments (order-independent)."""
    return json.dumps([name, args], sort_keys=True, default=str, ensure_ascii=False)


class ReadCallCache:
    """Results of this turn's read-only calls, keyed by `call_key`."""

    def __init__(self) -> None:
        self._turn: int | None = None
        self._calls: dict[str, asyncio.Future[Result]] = {}

    def clear(self) -> None:
        """Forget every cached call (a write ran or committed)."""
        self._calls.clear()

    def _for_turn(self, turn: int) -> dict[str, asyncio.Future[Result]]:
        if turn != self._turn:
            self._turn, self._calls = turn, {}
        return self._calls

    async def run(self, turn: int, name: str, args: dict[str, Any], call: Any) -> Result:
        """Return `await call()`, or the earlier identical call's result marked as a duplicate.

        `call` is a zero-argument coroutine function that runs the tool (never raises).
        """
        if name in WRITE_TOOLS:
            self.clear()
            return await call()
        calls = self._for_turn(turn)
        key = call_key(name, args)
        earlier = calls.get(key)
        if earlier is not None:
            await asyncio.wait({earlier})
            if not earlier.cancelled() and calls.get(key) is earlier:
                return duplicate(earlier.result())
        future: asyncio.Future[Result] = asyncio.get_running_loop().create_future()
        calls[key] = future
        try:
            result = await call()
        except BaseException:
            if calls.get(key) is future:
                del calls[key]
            future.cancel()
            raise
        if "error" in result and calls.get(key) is future:
            del calls[key]  # an error is not reused: a repeat may succeed
        future.set_result(result)
        return result


def duplicate(result: Result) -> Result:
    """The earlier result plus the don't-repeat instruction."""
    note = prompts.load("duplicate_call_note", 1)
    return {**result, "duplicate_call": True, "instruction": note}
