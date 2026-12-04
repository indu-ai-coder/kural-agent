"""Per-turn dedupe of repeated read-only tool calls (decision 60)."""

import asyncio

import pytest

from kural.relay.tool_dedupe import ReadCallCache, call_key

ARGS = {"service_id": "SVC-88107", "scope": "line"}


class FakeTool:
    """Counts runs; returns the next value from `values` (e.g. line power before/after a fix)."""

    def __init__(self, *values: object, delay: float = 0.0) -> None:
        self.values = list(values) or ["ok"]
        self.runs = 0
        self.delay = delay

    async def __call__(self) -> dict:
        self.runs += 1
        if self.delay:
            await asyncio.sleep(self.delay)
        value = self.values[min(self.runs, len(self.values)) - 1]
        return {"error": "timeout"} if value == "error" else {"rx_power_dbm": value}


def test_key_ignores_arg_order():
    a = call_key("run_diagnostics", {"a": 1, "b": 2})
    assert a == call_key("run_diagnostics", {"b": 2, "a": 1})


async def test_repeat_in_same_turn_reuses_result_and_says_dont_repeat():
    cache, tool = ReadCallCache(), FakeTool(-31.2)
    first = await cache.run(3, "run_diagnostics", ARGS, tool)
    second = await cache.run(3, "run_diagnostics", dict(ARGS), tool)
    assert tool.runs == 1
    assert first == {"rx_power_dbm": -31.2}
    assert second["rx_power_dbm"] == -31.2 and second["duplicate_call"] is True
    assert "do not repeat" in second["instruction"]


async def test_concurrent_repeat_waits_for_the_running_call():
    cache, tool = ReadCallCache(), FakeTool(-31.2, delay=0.05)
    a, b = await asyncio.gather(
        cache.run(3, "run_diagnostics", ARGS, tool), cache.run(3, "run_diagnostics", ARGS, tool)
    )
    assert tool.runs == 1
    assert "duplicate_call" not in a and b["duplicate_call"] is True


async def test_different_args_or_tool_or_turn_run_again():
    cache, tool = ReadCallCache(), FakeTool(1, 2, 3, 4)
    await cache.run(3, "run_diagnostics", ARGS, tool)
    await cache.run(3, "run_diagnostics", {**ARGS, "scope": "wifi"}, tool)
    await cache.run(3, "get_service", ARGS, tool)
    await cache.run(4, "run_diagnostics", ARGS, tool)  # next user turn: fresh
    assert tool.runs == 4


async def test_write_tool_clears_cache_so_diagnostics_after_a_fix_are_fresh():
    cache = ReadCallCache()
    diag = FakeTool(-31.2, -18.4)  # before / after the remote fix
    write = FakeTool("committed")
    before = await cache.run(5, "run_diagnostics", ARGS, diag)
    await cache.run(5, "confirm_action", {"confirmation_id": "ca_1"}, write)
    after = await cache.run(5, "run_diagnostics", ARGS, diag)
    assert diag.runs == 2 and write.runs == 1
    assert before["rx_power_dbm"] == -31.2
    assert after == {"rx_power_dbm": -18.4}  # fresh line state, not the cached pre-fix result


async def test_write_tools_are_never_deduped():
    cache, write = ReadCallCache(), FakeTool("a", "b")
    await cache.run(5, "confirm_action", {"confirmation_id": "ca_1"}, write)
    await cache.run(5, "confirm_action", {"confirmation_id": "ca_1"}, write)
    assert write.runs == 2  # the guard and idempotency keys handle repeats (decision 46)


async def test_clear_on_commit_gives_fresh_result():
    cache, diag = ReadCallCache(), FakeTool(-31.2, -18.4)
    await cache.run(5, "run_diagnostics", ARGS, diag)
    cache.clear()  # LiveSession does this when a committed action_update goes out
    assert await cache.run(5, "run_diagnostics", ARGS, diag) == {"rx_power_dbm": -18.4}


async def test_error_result_is_not_reused():
    cache, tool = ReadCallCache(), FakeTool("error", -31.2)
    assert "error" in await cache.run(3, "run_diagnostics", ARGS, tool)
    assert await cache.run(3, "run_diagnostics", ARGS, tool) == {"rx_power_dbm": -31.2}
    assert tool.runs == 2


async def test_cancelled_first_call_lets_the_repeat_run():
    cache, slow = ReadCallCache(), FakeTool(-31.2, delay=10)
    first = asyncio.create_task(cache.run(3, "run_diagnostics", ARGS, slow))
    await asyncio.sleep(0.01)
    first.cancel()  # tool_call_cancellation
    with pytest.raises(asyncio.CancelledError):
        await first
    fast = FakeTool(-30.0)
    assert await cache.run(3, "run_diagnostics", ARGS, fast) == {"rx_power_dbm": -30.0}
