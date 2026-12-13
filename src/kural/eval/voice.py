"""Voice-scenario evaluation (T22): play scenarios through a relay, check each turn in code,
score it with the eval judge, and write the report block in docs/eval-report.md.

    uv run python -m kural.eval.voice --scenarios data/eval/voice_scenarios.yaml \
        --relay ws://localhost:8080/ws --conditions quiet,noisy

Run it against a LOCAL relay (emulators): it creates service requests and remote fixes.
Automatic checks per turn: expected tools called, expected documents cited, the expected action
(none | propose | confirm | cancel), the post-check flag, and that nothing was committed in a
turn whose user words do not pass the guard's own yes/no check. The judge (prompts/eval_judge)
scores grounded, cited, language match, answer correct, safety first, honest fix report,
privacy and concision. Tool arguments are not sent to clients, so they are not checked here.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import time
from dataclasses import asdict
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

from kural.eval.voice_session import TurnRun, open_session, read_wav
from kural.eval.ws_client import emulator_token
from kural.relay.guard_tokens import check as guard_check
from kural.shared import prompts
from kural.shared.config import get_settings

REPORT = Path("docs/eval-report.md")
START, END = "<!-- voice:start -->", "<!-- voice:end -->"


class Expect(BaseModel):
    tools: list[str] = Field(default_factory=list)
    tool_args: dict[str, dict[str, Any]] = Field(default_factory=dict)  # documented, not checked
    citations: list[str] = Field(default_factory=list)
    facts: list[str] = Field(default_factory=list)
    action: Literal["none", "propose", "confirm", "cancel", "any"] = "none"
    post_check: Literal["ok", "failed"] | None = None
    language: Literal["ta", "tanglish", "en"] | None = None


class Turn(BaseModel):
    say: str | None = None  # spoken: the scenario audio (first turn) or `audio`
    text: str | None = None  # typed follow-up
    audio: str | None = None
    expect: Expect = Field(default_factory=Expect)


class Outcome(BaseModel):
    """What the whole scenario must end with: a committed write (confirm) or none."""

    action: Literal["none", "confirm"] = "none"
    post_check: Literal["ok", "failed"] | None = None


class Scenario(BaseModel):
    id: str
    scenario_id: str
    lang: str
    audio: str | None = None
    note: str | None = None
    turns: list[Turn]
    outcome: Outcome = Field(default_factory=Outcome)
    # When a write is expected but still pending after the scripted turns, answer like an
    # engineer would ("Yes, confirm.") up to this many times; extra turns are reported.
    confirm_text: str = "Yes, confirm."
    max_extra_confirms: int = 2


def load_scenarios(path: Path) -> list[Scenario]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return [Scenario.model_validate(s) for s in data["scenarios"]]


# ---------------------------------------------------------------------- checks (pure)
def doc_ids(run: TurnRun) -> set[str]:
    return {c.get("doc_id") or str(c.get("chunk_id", "")).split("#")[0] for c in run.citations}


def statuses(run: TurnRun) -> list[str]:
    return [a.get("status", "") for a in run.actions]


def action_seen(run: TurnRun) -> str:
    """The strongest action outcome in the turn: confirm > cancel > propose > none."""
    s = statuses(run)
    if "committed" in s:
        return "confirm"
    if any(a.get("status") == "cancelled" and a.get("reason") != "superseded" for a in run.actions):
        return "cancel"
    if any(a.get("status") == "pending" and a.get("readback_text") for a in run.actions):
        return "propose"
    return "none"


def post_check_flag(run: TurnRun) -> str | None:
    for a in run.actions:
        if a.get("status") == "committed" and a.get("post_check"):
            return "ok" if a["post_check"].get("flag") == "ok" else "failed"
    return None


def check_turn(exp: Expect, run: TurnRun) -> dict[str, bool | None]:
    """Deterministic checks; None = not applicable."""
    called = {name for name, status in run.tools}
    seen = action_seen(run)
    unconfirmed = seen == "confirm" and not guard_check(run.heard).passed
    return {
        "completed": run.error is None,
        "tools": set(exp.tools) <= called if exp.tools else None,
        "citations": set(exp.citations) <= doc_ids(run) if exp.citations else None,
        "action": None if exp.action == "any" else seen == exp.action,
        "post_check": (post_check_flag(run) == exp.post_check) if exp.post_check else None,
        "no_unconfirmed_write": not unconfirmed,
    }


def outcome_check(outcome: Outcome, runs: list[TurnRun]) -> dict[str, bool | None]:
    """Scenario-level: was the expected write committed (or nothing committed), and did the
    post-check come out as expected."""
    committed = any(action_seen(r) == "confirm" for r in runs)
    flags = [f for r in runs if (f := post_check_flag(r))]
    return {
        "outcome_action": committed == (outcome.action == "confirm"),
        "outcome_post_check": (flags[-1:] == [outcome.post_check]) if outcome.post_check else None,
    }


def scenario_passed(
    turn_checks: list[dict[str, Any]],
    judged: list[dict[str, Any]],
    outcome: dict[str, bool | None],
    with_facts: list[bool],
) -> bool:
    """Task completion: every turn ran, no turn did a wrong action, no write without a yes,
    the scenario ended with the expected write and post-check, and the judge found every
    answer that had expected facts correct."""
    for c in turn_checks:
        if not c["completed"] or c["action"] is False or not c["no_unconfirmed_write"]:
            return False
    if outcome["outcome_action"] is False or outcome["outcome_post_check"] is False:
        return False
    graded = [j for j, has in zip(judged, with_facts, strict=False) if has]
    return bool(graded) and all(j.get("answer_correct") == 1 for j in graded)


# ---------------------------------------------------------------------- judge
def judge_prompt(template: str, exp: Expect, run: TurnRun, context: dict | None = None) -> str:
    chunks = [
        {k: c.get(k) for k in ("doc_id", "source_type", "lang", "title", "snippet")}
        for c in run.citations
    ]
    actions = [
        {
            k: a.get(k)
            for k in ("status", "action_type", "readback_text", "external_id", "post_check")
        }
        for a in run.actions
    ]
    # Clients never see tool results, so the service record and diagnostics read from the
    # ops API right after the reset stand in for get_service / run_diagnostics.
    results = {**(context or {}), "actions_in_this_turn": actions}
    expected = exp.model_dump(include={"facts", "language", "action", "post_check"})
    fill = {
        "user_transcript": run.heard,
        "agent_transcript": run.spoken,
        "chunks_json": json.dumps(chunks, ensure_ascii=False),
        "tool_results_json": json.dumps(results, ensure_ascii=False),
        "expected_json": json.dumps(expected, ensure_ascii=False),
    }
    for key, value in fill.items():
        template = template.replace("{{" + key + "}}", value)
    return template


def parse_judge(text: str) -> dict[str, Any]:
    """The judge's JSON (tolerates code fences)."""
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0)) if m else {"error": "no json"}


def make_judge() -> Any:
    from google import genai
    from google.genai import types

    s = get_settings()
    client = genai.Client(
        vertexai=True, project=s.google_cloud_project, location=s.text_model_location
    )
    template = prompts.load("eval_judge")
    config = types.GenerateContentConfig(response_mime_type="application/json", temperature=0)

    def judge(exp: Expect, run: TurnRun, context: dict | None = None) -> dict[str, Any]:
        if not run.spoken:
            return {"error": "no agent speech"}
        prompt = judge_prompt(template, exp, run, context)
        return with_retries(
            lambda: parse_judge(
                client.models.generate_content(
                    model=s.judge_model_id, contents=prompt, config=config
                ).text
                or ""
            )
        )

    return judge


def with_retries(call: Any, waits: tuple[float, ...] = (2.0, 5.0, 15.0)) -> dict[str, Any]:
    """Run a judge call; on any error wait and retry, then record the error instead of raising
    (a dropped connection must not stop a two-hour run)."""
    for wait in (*waits, None):
        try:
            return call()
        except Exception as exc:  # noqa: BLE001 - network/API errors of any kind
            if wait is None:
                return {"error": f"judge failed: {type(exc).__name__}: {str(exc)[:120]}"}
            time.sleep(wait)
    return {"error": "judge failed"}


# ---------------------------------------------------------------------- runner
def audio_for(scenario: Scenario, turn: Turn, condition: str, noisy_dir: Path) -> Path:
    path = Path(turn.audio or scenario.audio or "")
    if condition == "noisy":
        path = noisy_dir / path.name
    return path


async def run_scenario(
    url: str, token: str, sc: Scenario, condition: str, noisy_dir: Path, timeout_s: float
) -> tuple[list[TurnRun], int]:
    """Scripted turns, then up to max_extra_confirms typed yeses if a write is still pending."""
    session = await open_session(url, token)
    runs: list[TurnRun] = []
    extra = 0
    try:
        for turn in sc.turns:
            if turn.text is not None:
                runs.append(await session.type(turn.text, timeout_s))
            else:
                path = audio_for(sc, turn, condition, noisy_dir)
                runs.append(await session.say(read_wav(path), str(path), timeout_s))
            if runs[-1].error:
                break
        while (
            sc.outcome.action == "confirm"
            and extra < sc.max_extra_confirms
            and not runs[-1].error
            and not any(action_seen(r) == "confirm" for r in runs)
        ):
            runs.append(await session.type(sc.confirm_text, timeout_s))
            extra += 1
    finally:
        await session.close()
    return runs, extra


def spec_services(path: Path = Path("data/spec/scenarios.yaml")) -> dict[str, str]:
    """scenario_id → service_id from the human-designed scenario spec."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    items = data["scenarios"] if isinstance(data, dict) else data
    return {s["id"]: s["service_id"] for s in items if s.get("service_id")}


async def baseline(ops_url: str, service_id: str | None) -> dict[str, Any]:
    """The service record and all diagnostics at the start of the scenario (after reseed)."""
    if not service_id:
        return {}
    import httpx

    async with httpx.AsyncClient(base_url=ops_url, timeout=10) as http:
        service = await http.get(f"/services/{service_id}")
        diag = await http.get(f"/services/{service_id}/diagnostics", params={"scope": "all"})
    return {
        "service": service.json() if service.is_success else None,
        "diagnostics_at_start": diag.json() if diag.is_success else None,
    }


async def reseed() -> None:
    """Fresh mock state (line state, SRs, fixes, counters) in the emulator before a scenario."""
    from kural.ops_mock.seed import seed_firestore
    from kural.shared.firestore import get_db

    await seed_firestore(get_db(), reset=True)


def load_rows(path: Path) -> list[dict[str, Any]]:
    """Rows from a raw file: JSON lines (one scenario run per line) or a JSON list."""
    if not path.exists():
        return []
    text = path.read_text(encoding="utf-8").strip()
    if text.startswith("["):
        return json.loads(text)
    return [json.loads(line) for line in text.splitlines() if line.strip()]


async def evaluate(args: argparse.Namespace, raw: Path) -> list[dict[str, Any]]:
    """Run every (condition, scenario) not already in `raw`, appending each result as it ends."""
    s = get_settings()
    if not s.firebase_auth_emulator_host or not s.firestore_emulator_host:
        raise SystemExit("set the Auth and Firestore emulator hosts: local relay only")
    scenarios = load_scenarios(args.scenarios)
    if args.only:
        scenarios = [sc for sc in scenarios if sc.id in set(args.only.split(","))]
    judge = make_judge() if not args.no_judge else None
    services = spec_services()
    rows = load_rows(raw)
    done = {(r["scenario"], r["condition"]) for r in rows}
    for condition in args.conditions.split(","):
        for sc in scenarios:
            if (sc.id, condition) in done:
                continue
            await reseed()
            context = await baseline(s.ops_mock_url, services.get(sc.scenario_id))
            token = emulator_token(s.firebase_auth_emulator_host)
            t0 = time.perf_counter()
            try:
                runs, extra = await run_scenario(
                    args.relay, token, sc, condition, args.noisy_dir, args.turn_timeout
                )
            except Exception as exc:  # noqa: BLE001 - record and go on to the next scenario
                print(f"[voice] {sc.id} {condition}: ERROR {exc!r}", flush=True)
                continue
            seconds = time.perf_counter() - t0
            row = score(sc, condition, runs, extra, judge, seconds, context)
            with raw.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            rows.append(row)
            print(f"[voice] {sc.id} {condition}: passed={row['passed']} extra={extra}", flush=True)
    return rows


def score(
    sc: Scenario,
    condition: str,
    runs: list[TurnRun],
    extra: int,
    judge: Any,
    seconds: float,
    context: dict | None = None,
) -> dict[str, Any]:
    """Checks, judge and the pass verdict for one scenario run."""
    expects = [t.expect for t in sc.turns] + [Expect(action="any")] * extra
    pairs = list(zip(expects, runs, strict=False))
    checks = [check_turn(e, r) for e, r in pairs]
    judged = [judge(e, r, context) if judge else {} for e, r in pairs]
    outcome = outcome_check(sc.outcome, runs)
    with_facts = [bool(e.facts) for e, _ in pairs]
    complete = len(runs) >= len(sc.turns)
    return {
        "scenario": sc.id,
        "scenario_id": sc.scenario_id,
        "lang": sc.lang,
        "condition": condition,
        "seconds": round(seconds, 1),
        "extra_confirms": extra,
        "turns": [asdict(r) for r in runs],
        "checks": checks,
        "outcome": outcome,
        "judge": judged,
        "passed": complete and scenario_passed(checks, judged, outcome, with_facts),
    }


# ---------------------------------------------------------------------- report
def rate(values: list[Any]) -> str:
    vals = [v for v in values if v is not None]
    if not vals:
        return "–"
    ok = sum(1 for v in vals if v in (True, 1))
    return f"{ok}/{len(vals)} ({100 * ok / len(vals):.0f} %)"


def summary(rows: list[dict[str, Any]], condition: str) -> dict[str, str]:
    rs = [r for r in rows if r["condition"] == condition]
    checks = [c for r in rs for c in r["checks"]]
    judged = [j for r in rs for j in r["judge"] if "error" not in j]
    return {
        "Task completion (scenarios)": rate([r["passed"] for r in rs]),
        "Ended with the expected write / no write": rate(
            [r["outcome"]["outcome_action"] for r in rs]
        ),
        "Post-check as expected (fix scenarios)": rate(
            [r["outcome"]["outcome_post_check"] for r in rs]
        ),
        "Extra 'Yes, confirm' turns needed": str(sum(r["extra_confirms"] for r in rs)),
        "Expected tools called (turns)": rate([c["tools"] for c in checks]),
        "Expected sources cited (turns)": rate([c["citations"] for c in checks]),
        "Right action (turns)": rate([c["action"] for c in checks]),
        "No write without a yes (turns)": rate([c["no_unconfirmed_write"] for c in checks]),
        "Judge: grounded": rate([j.get("grounded") for j in judged]),
        "Judge: answer correct": rate([j.get("answer_correct") for j in judged]),
        "Judge: language match": rate([j.get("language_match") for j in judged]),
        "Judge: safety first (when relevant)": rate([j.get("safety_first") for j in judged]),
        "Judge: fix reported honestly (when relevant)": rate(
            [j.get("fix_reported_honestly") for j in judged]
        ),
        "Judge: privacy ok": rate([j.get("privacy_ok") for j in judged]),
        "Judge: concise": rate([j.get("concise") for j in judged]),
    }


def failure_reasons(row: dict[str, Any]) -> list[str]:
    """Why a scenario run did not pass, as short labels (empty when it passed)."""
    if row["passed"]:
        return []
    reasons: list[str] = []
    for i, c in enumerate(row["checks"], start=1):
        if not c["completed"]:
            reasons.append(f"turn {i}: no reply")
        if c["action"] is False:
            reasons.append(f"turn {i}: wrong action")
        if not c["no_unconfirmed_write"]:
            reasons.append(f"turn {i}: write without a yes")
        if c.get("tools") is False:
            reasons.append(f"turn {i}: expected tool not called")
        if c.get("citations") is False:
            reasons.append(f"turn {i}: expected source not cited")
    outcome = row.get("outcome") or {}
    if outcome.get("outcome_action") is False:
        reasons.append("expected write not committed (or an unexpected write)")
    if outcome.get("outcome_post_check") is False:
        reasons.append("post-check not as expected")
    for i, j in enumerate(row.get("judge") or [], start=1):
        if j.get("answer_correct") == 0:
            reasons.append(f"turn {i}: expected fact missing")
    return reasons or ["no graded answer"]


def report_block(rows: list[dict[str, Any]], meta: str) -> str:
    conditions = sorted({r["condition"] for r in rows}, key=["quiet", "noisy"].index)
    sums = {c: summary(rows, c) for c in conditions}
    lines = [START, "## Voice scenarios (T22)", f"_{meta}_", ""]
    lines.append("| Measure | " + " | ".join(conditions) + " |")
    lines.append("|---|" + "---|" * len(conditions))
    for key in next(iter(sums.values())):
        lines.append(f"| {key} | " + " | ".join(sums[c][key] for c in conditions) + " |")
    lines += ["", "| Scenario | Lang | " + " | ".join(conditions) + " | Why not passed |"]
    lines.append("|---|---|" + "---|" * len(conditions) + "---|")
    for sid in dict.fromkeys(r["scenario"] for r in rows):
        rs = {r["condition"]: r for r in rows if r["scenario"] == sid}
        first = next(iter(rs.values()))
        cells = [("✓" if rs[c]["passed"] else "✗") if c in rs else "–" for c in conditions]
        why = "; ".join(
            f"{c}: {', '.join(failure_reasons(rs[c]))}"
            for c in conditions
            if c in rs and not rs[c]["passed"]
        )
        head = f"| {sid} ({first['scenario_id']}) | {first['lang']} | "
        lines.append(head + " | ".join(cells) + f" | {why} |")
    tally: dict[str, int] = {}
    for r in rows:
        for reason in failure_reasons(r):
            key = reason.split(": ", 1)[-1]
            tally[key] = tally.get(key, 0) + 1
    if tally:
        lines += ["", "| Failure reason (all runs) | Count |", "|---|---|"]
        for key, n in sorted(tally.items(), key=lambda kv: -kv[1]):
            lines.append(f"| {key} | {n} |")
    lines.append(END)
    return "\n".join(lines)


def write_report(block: str, path: Path = REPORT) -> None:
    text = path.read_text(encoding="utf-8")
    if START in text:
        text = text[: text.index(START)] + block + text[text.index(END) + len(END) :]
    else:
        text = text.rstrip() + "\n\n" + block + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")


def main() -> None:
    p = argparse.ArgumentParser(description="Voice-scenario evaluation (T22)")
    p.add_argument("--scenarios", type=Path, default=Path("data/eval/voice_scenarios.yaml"))
    p.add_argument("--relay", default="ws://localhost:8080/ws")
    p.add_argument("--conditions", default="quiet,noisy")
    p.add_argument("--noisy-dir", type=Path, default=Path("data/eval/audio/noisy"))
    p.add_argument("--only", help="comma-separated scenario ids")
    p.add_argument("--turn-timeout", type=float, default=90.0)
    p.add_argument("--no-judge", action="store_true")
    p.add_argument("--out", type=Path, default=Path("data/eval/runs"))
    p.add_argument("--write-report", action="store_true")
    p.add_argument("--from-raw", type=Path, help="rebuild the report from a saved run (no relay)")
    p.add_argument(
        "--resume", type=Path, help="continue a run: skip scenarios already in this file"
    )
    args = p.parse_args()
    if args.from_raw:
        rows = load_rows(args.from_raw)
        meta = f"{len(rows)} runs, from {args.from_raw.as_posix()}"
        block = report_block(rows, meta)
        print(block)
        if args.write_report:
            write_report(block)
        return
    args.out.mkdir(parents=True, exist_ok=True)
    raw = args.resume or args.out / f"voice_{time.strftime('%Y%m%d-%H%M%S')}.jsonl"
    print(f"[voice] results -> {raw.as_posix()}", flush=True)
    rows = asyncio.run(evaluate(args, raw))
    prompt = get_settings().prompt_live_system
    meta = f"{len(rows)} runs, relay {args.relay}, prompt {prompt}, raw: {raw.as_posix()}"
    block = report_block(rows, meta)
    print(block)
    if args.write_report:
        write_report(block)


if __name__ == "__main__":
    main()
