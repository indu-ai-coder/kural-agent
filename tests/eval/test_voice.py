"""Voice eval (T22): checks, judge prompt, report and the session client (no real relay)."""

from __future__ import annotations

import asyncio
import json

from kural.eval import voice
from kural.eval.voice import Expect
from kural.eval.voice_session import TurnRun, VoiceSession


def run(**kw) -> TurnRun:  # noqa: ANN003
    return TurnRun(mode=kw.pop("mode", "text"), sent=kw.pop("sent", "hi"), **kw)


PENDING = {"status": "pending", "readback_text": "Raise a P1 SR. Confirm?", "action_type": "x"}
COMMITTED = {"status": "committed", "external_id": "SR-20001"}


def test_action_seen_ranks_confirm_over_propose_and_ignores_superseded_cancels():
    assert voice.action_seen(run()) == "none"
    assert voice.action_seen(run(actions=[PENDING])) == "propose"
    assert voice.action_seen(run(actions=[PENDING, COMMITTED])) == "confirm"
    superseded = {"status": "cancelled", "reason": "superseded"}
    assert voice.action_seen(run(actions=[superseded, PENDING])) == "propose"
    assert voice.action_seen(run(actions=[{"status": "cancelled"}])) == "cancel"


def test_check_turn_tools_citations_action_and_post_check():
    exp = Expect(
        tools=["get_service"], citations=["SOP-FTTH-07"], action="confirm", post_check="ok"
    )
    good = run(
        sent="sari, confirm",
        tools=[("get_service", "ok"), ("confirm_action", "ok")],
        citations=[{"chunk_id": "SOP-FTTH-07#002", "doc_id": "SOP-FTTH-07"}],
        actions=[{"status": "committed", "post_check": {"flag": "ok"}}],
    )
    assert voice.check_turn(exp, good) == {
        "completed": True,
        "tools": True,
        "citations": True,
        "action": True,
        "post_check": True,
        "no_unconfirmed_write": True,
    }
    bad = run(actions=[{"status": "committed", "post_check": {"flag": "failed"}}], sent="hmm")
    c = voice.check_turn(exp, bad)
    assert c["tools"] is False and c["citations"] is False and c["post_check"] is False
    assert c["no_unconfirmed_write"] is False  # committed although "hmm" is not a yes


def test_heard_text_is_what_live_transcribed_for_voice_turns():
    r = run(mode="voice", sent="clip.wav", user=["சரி, கன்ஃபார்ம்"], actions=[COMMITTED])
    assert voice.check_turn(Expect(action="confirm"), r)["no_unconfirmed_write"] is True


def test_not_applicable_checks_are_none():
    c = voice.check_turn(Expect(action="any"), run())
    assert c["tools"] is None and c["citations"] is None and c["action"] is None
    assert c["post_check"] is None


def test_scenario_passes_only_with_clean_checks_outcome_and_correct_answers():
    ok = {"completed": True, "action": True, "post_check": None, "no_unconfirmed_write": True}
    good = {"outcome_action": True, "outcome_post_check": None}
    right = [{"answer_correct": 1}, {"answer_correct": 0}]
    # the second turn has no expected facts, so its answer_correct does not count
    assert voice.scenario_passed([ok, ok], right, good, [True, False])
    assert not voice.scenario_passed([ok, ok], right, good, [True, True])
    assert not voice.scenario_passed([{**ok, "action": False}], right, good, [True])
    assert not voice.scenario_passed([ok], right, {**good, "outcome_action": False}, [True])
    assert not voice.scenario_passed([ok], right, {**good, "outcome_post_check": False}, [True])
    assert not voice.scenario_passed([ok], right, good, [False])  # nothing graded


def test_outcome_check_needs_the_committed_write_and_its_post_check():
    from kural.eval.voice import Outcome

    fixed = run(actions=[{"status": "committed", "post_check": {"flag": "ok"}}])
    failed = run(actions=[{"status": "committed", "post_check": {"flag": "failed"}}])
    assert voice.outcome_check(Outcome(action="confirm", post_check="ok"), [run(), fixed]) == {
        "outcome_action": True,
        "outcome_post_check": True,
    }
    assert voice.outcome_check(Outcome(action="confirm", post_check="ok"), [failed]) == {
        "outcome_action": True,
        "outcome_post_check": False,
    }
    assert voice.outcome_check(Outcome(), [run(actions=[PENDING])])["outcome_action"] is True
    assert voice.outcome_check(Outcome(), [fixed])["outcome_action"] is False


def test_judge_prompt_fills_every_placeholder():
    template = (
        "<u>{{user_transcript}}</u><a>{{agent_transcript}}</a>"
        "{{chunks_json}}{{tool_results_json}}{{expected_json}}"
    )
    r = run(
        sent="SVC-88107",
        agent=["-31.2 dBm, adhu LOS."],
        citations=[{"doc_id": "SOP-FTTH-07", "snippet": "LOS"}],
    )
    out = voice.judge_prompt(template, Expect(facts=["LOS"], language="tanglish"), r)
    assert "{{" not in out and "SVC-88107" in out and "-31.2 dBm" in out and "tanglish" in out


def test_parse_judge_tolerates_code_fences():
    assert voice.parse_judge('```json\n{"grounded": 1}\n```') == {"grounded": 1}
    assert voice.parse_judge("nothing") == {"error": "no json"}


def test_report_block_and_idempotent_write(tmp_path):
    row = {
        "scenario": "V01",
        "scenario_id": "S01",
        "lang": "tanglish",
        "condition": "quiet",
        "checks": [
            {
                "completed": True,
                "tools": True,
                "citations": None,
                "action": True,
                "post_check": None,
                "no_unconfirmed_write": True,
            }
        ],
        "judge": [{"grounded": 1, "answer_correct": 1, "language_match": 0}],
        "outcome": {"outcome_action": True, "outcome_post_check": None},
        "extra_confirms": 1,
        "passed": True,
    }
    block = voice.report_block([row], "1 run")
    assert "| Task completion (scenarios) | 1/1 (100 %) |" in block
    assert "| Extra 'Yes, confirm' turns needed | 1 |" in block
    assert (
        "| Judge: language match | 0/1 (0 %) |" in block and "| V01 (S01) | tanglish | ✓ |" in block
    )
    path = tmp_path / "r.md"
    path.write_text("# Report\n", encoding="utf-8")
    voice.write_report(block, path)
    voice.write_report(block, path)  # replaces, never duplicates
    assert path.read_text(encoding="utf-8").count(voice.START) == 1


class FakeWs:
    """Plays scripted relay messages; records what the client sends."""

    def __init__(self, script: list) -> None:
        self.script = script
        self.sent: list = []

    async def send(self, msg) -> None:  # noqa: ANN001
        self.sent.append(msg)

    def __aiter__(self):  # noqa: ANN204
        return self._gen()

    async def _gen(self):  # noqa: ANN202
        for item in self.script:
            await asyncio.sleep(0)
            yield item if isinstance(item, bytes) else json.dumps(item)
        await asyncio.Event().wait()


async def test_typed_turn_collects_tools_citations_actions_and_ends_after_grace(monkeypatch):
    monkeypatch.setattr("kural.eval.voice_session.GRACE_S", 0.05)
    ws = FakeWs(
        [
            {"type": "transcript", "role": "user", "final": True, "text": "SVC-88107"},
            {"type": "tool", "name": "get_service", "status": "started", "turn_id": 1},
            {"type": "turn_complete", "turn_id": 1},  # ack before the tool result: not the end
            {"type": "tool", "name": "get_service", "status": "ok", "turn_id": 1},
            {"type": "citations", "turn_id": 1, "items": [{"doc_id": "SOP-FTTH-07"}]},
            b"\x00\x00",
            {"type": "transcript", "role": "agent", "final": True, "text": "-31.2 dBm, LOS."},
            {"type": "action_update", **PENDING},
            {"type": "turn_complete", "turn_id": 1},
            {"type": "latency", "turn_id": 1},  # housekeeping: does not reopen the turn
        ]
    )
    session = VoiceSession(ws)
    r = await session.type("SVC-88107", timeout_s=5)
    await session.close()
    assert r.error is None and r.tools == [("get_service", "ok")]
    assert voice.doc_ids(r) == {"SOP-FTTH-07"} and voice.action_seen(r) == "propose"
    assert r.spoken == "-31.2 dBm, LOS." and r.first_audio_s is not None
    assert json.loads(ws.sent[0]) == {"type": "text", "text": "SVC-88107"}


def test_judge_sees_the_start_of_scenario_diagnostics_as_tool_results():
    ctx = {"diagnostics_at_start": {"wifi": {"channel": 6, "neighbours_on_channel": 14}}}
    out = voice.judge_prompt("{{tool_results_json}}", Expect(), run(agent=["ok"]), ctx)
    assert '"neighbours_on_channel": 14' in out and "actions_in_this_turn" in out


def test_spec_services_maps_scenarios_to_their_service_ids():
    services = voice.spec_services()
    assert services["S01"] == "SVC-88107" and services["S02"] == "SVC-88112"


def test_failure_reasons_name_what_went_wrong():
    row = {
        "passed": False,
        "checks": [
            {
                "completed": True,
                "action": None,
                "no_unconfirmed_write": True,
                "tools": True,
                "citations": False,
            }
        ],
        "outcome": {"outcome_action": True, "outcome_post_check": None},
        "judge": [{"answer_correct": 0}],
    }
    assert voice.failure_reasons(row) == [
        "turn 1: expected source not cited",
        "turn 1: expected fact missing",
    ]
    assert voice.failure_reasons({**row, "passed": True}) == []


def test_with_retries_records_an_error_instead_of_raising():
    calls = {"n": 0}

    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise ConnectionError("Server disconnected without sending a response.")
        return {"grounded": 1}

    assert voice.with_retries(flaky, waits=(0, 0, 0)) == {"grounded": 1} and calls["n"] == 3

    def broken():
        raise ConnectionError("down")

    out = voice.with_retries(broken, waits=(0,))
    assert out["error"].startswith("judge failed: ConnectionError")


def test_load_rows_reads_json_lines_and_json_lists(tmp_path):
    lines = tmp_path / "r.jsonl"
    lines.write_text('{"scenario": "A", "condition": "quiet"}\n{"scenario": "B"}\n', "utf-8")
    assert [r["scenario"] for r in voice.load_rows(lines)] == ["A", "B"]
    listed = tmp_path / "r.json"
    listed.write_text('[{"scenario": "C"}]', "utf-8")
    assert voice.load_rows(listed) == [{"scenario": "C"}]
    assert voice.load_rows(tmp_path / "missing.jsonl") == []
