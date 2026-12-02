"""T04b corpus generation: specs, front matter, fact/leak checks, retries, reviewed protection.

No live model calls: a fake `generate` returns canned JSON.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from kural.ingest.corpus_docs import (
    anchors,
    fact_status,
    front_matter_errors,
    is_leak,
    is_reviewed,
    parse,
    pasted_english,
    render,
    tamil_share,
)
from kural.ingest.corpus_gen import (
    build_meta,
    check,
    fill_prompt,
    generate_corpus,
    generate_doc,
    make_context,
    prompt_for,
    report,
)
from kural.ingest.corpus_spec import DISTRACTORS, forbidden_facts
from kural.ingest.generate import run_corpus

ROOT = Path(__file__).resolve().parents[2]
SPEC = ROOT / "data/spec/scenarios.yaml"


@pytest.fixture(scope="module")
def built():
    specs, ctx, scenarios = make_context(SPEC)
    return {s.doc_id: s for s in specs}, ctx, scenarios


def tamil_body(spec) -> str:
    """A body that passes every check for a spec (facts as anchors + interleaved words)."""
    lines = []
    for fact in spec.facts:
        words = " ".join(f"{w} பற்றி" for w in fact.replace(";", " ").split())
        lines.append(f"[2026-11-18 22:10] Karthik (NOC night): இது முக்கியம் {words}")
    while len(lines) < 6:
        lines.append("[2026-11-18 22:20] Suresh (Fibre night): சரி அண்ணா, காலையில பாக்கலாம்")
    return "\n".join(lines)


def english_body(spec) -> str:
    return "\n\n".join(["## 1. Safety", "Never look into a fibre end."] + spec.facts)


def body_for(spec) -> str:
    return tamil_body(spec) if spec.lang == "ta" else english_body(spec)


# ------------------------------------------------------------------ specs
def test_43_docs_with_the_planned_mix(built):
    specs, _, _ = built
    assert len(specs) == 43
    counts = {
        t: sum(s.source_type == t for s in specs.values())
        for t in ("sop", "manual", "ticket", "chat", "wiki")
    }  # noqa: E501
    assert counts == {"sop": 9, "manual": 6, "ticket": 10, "chat": 12, "wiki": 6}
    assert sum(not s.is_distractor for s in specs.values()) == 22
    assert len(DISTRACTORS) == 21


def test_shared_documents_merge_facts_from_every_scenario(built):
    specs, _, scenarios = built
    stb = specs["MAN-STB-01"]
    assert stb.scenario_ids == ["S03", "S05"] and len(stb.facts) == 3
    expected = {
        f
        for s in scenarios
        for d in s.get("documents") or []
        if d["doc_id"] == "SOP-DTH-02"
        for f in d["must_contain"]
    }
    assert set(specs["SOP-DTH-02"].facts) == expected


def test_metadata_is_derived(built):
    specs, _, _ = built
    assert specs["CHAT-20261118-NOC"].cabinet_ids == ["CAB-C14"]
    assert specs["CHAT-20261118-NOC"].date == "2026-11-18"
    assert specs["TKT-5521"].date == "2026-08"  # "in August"
    assert specs["TKT-5530"].date == "2026-03"
    assert specs["SOP-WIFI-03"].service_tags == ["ftth", "wifi"]
    assert specs["MAN-MESH-01"].service_tags == ["ftth", "wifi"]
    assert specs["SOP-FTTH-07"].cabinet_ids == []
    assert specs["TKT-5508"].ta_note is True


def test_forbidden_facts_exclude_own_and_cover_others(built):
    specs, ctx, _ = built
    spec = specs["SOP-FTTH-07"]
    forbidden = forbidden_facts(spec, ctx.scenario_specs)
    assert not set(spec.facts) & set(forbidden)
    assert any("CAB-C16" in f for f in forbidden)
    assert len(forbidden_facts(specs["WIKI-06"], ctx.scenario_specs)) == sum(
        len(s.facts) for s in ctx.scenario_specs
    )


def test_prompt_is_fully_filled(built):
    specs, ctx, _ = built
    prompt = prompt_for(specs["CHAT-20261118-NOC"], ctx)
    assert "{{" not in prompt and "22:40" in prompt and '"date": "2026-11-18"' in prompt
    with pytest.raises(ValueError, match="placeholder"):
        fill_prompt("a {{x}} b {{y}}", {"x": "1"})


# ------------------------------------------------------------------ front matter
def test_render_parse_roundtrip_and_validation(built):
    specs, _, _ = built
    spec = specs["CHAT-20261118-NOC"]
    meta = build_meta(spec, 'Splitter "alarm"')
    assert meta["title"] == 'CHAT-20261118-NOC Splitter "alarm"'
    parsed, body = parse(render(meta, "hello"))
    assert parsed == meta and body == "hello\n"
    assert front_matter_errors(parsed, "CHAT-20261118-NOC") == []
    bad = parsed | {"source_type": "email", "uri": "x", "cabinet_ids": ["C14"], "lang": "fr"}
    assert len(front_matter_errors(bad)) == 4
    assert front_matter_errors({"doc_id": "X"})[0].startswith("missing key")
    with pytest.raises(ValueError):
        parse("no front matter")


def test_is_reviewed(tmp_path, built):
    specs, _, _ = built
    path = tmp_path / "a.md"
    assert not is_reviewed(path)
    meta = build_meta(specs["WIKI-02"], "x")
    path.write_text(render(meta, "b"), encoding="utf-8")
    assert not is_reviewed(path)
    path.write_text(render(meta | {"reviewed_by": "IK"}, "b"), encoding="utf-8")
    assert is_reviewed(path)


# ------------------------------------------------------------------ fact checks
def test_anchors():
    fact = "Below -27 dBm is low; below −30 dBm LOS; check CAB-C14 at 22:40, 40% and 1×8"
    assert anchors(fact) == ["-27", "-30", "cab-c14", "22:40", "40%", "1", "8"]


def test_fact_status_strict_on_numbers_loose_on_words():
    fact = "Below -27 dBm is a low-power fault; check the cabinet splitter"
    assert fact_status(
        fact, "Readings below -27 dBm mean a low-power fault at the cabinet splitter.", "en"
    )[0]  # noqa: E501
    ok, missing = fact_status(fact, "Readings below -28 dBm mean a low-power fault.", "en")
    assert not ok and "-27" in missing
    assert not fact_status(fact, "-27 only", "en")[0]  # words missing


def test_cabinet_variants_and_tamil_words():
    fact = "Fibre team told to check the C-14 splitter; CAB-C14 alarm at 22:40"
    tamil = "22:40-க்கு C14 cabinet-ல splitter alarm, fibre team-ஐ check பண்ண சொல்லியாச்சு"
    assert fact_status(fact, tamil, "ta")[0]


def test_pasted_english_and_tamil_share():
    fact = "NOC night shift saw a splitter alarm on CAB-C14 at 22:40"
    assert pasted_english(fact, "மச்சி, NOC night shift saw a splitter alarm on CAB-C14 at 22:40")
    assert not pasted_english(fact, "NOC night shift-ல 22:40-க்கு CAB-C14-ல splitter alarm")
    assert tamil_share("abc") == 0 and tamil_share("அம்மா") == 1


def test_leak_needs_anchors_and_words():
    fact = "March: CAB-C16 feeder cut by excavation; 12 splice sleeves used; restored in 6 h"
    assert is_leak(
        fact,
        "In March the CAB-C16 feeder was cut by excavation: 12 splice sleeves used, "
        "restored in 6 h",
    )
    assert not is_leak(fact, "CAB-C16 had 12 customers")  # anchors alone are not a leak
    assert not is_leak(
        "Amber LED means weak backhaul", "Amber LED means weak backhaul"
    )  # < 2 anchors


def test_check_flags_chat_format_and_pasted_facts(built):
    specs, ctx, _ = built
    spec = specs["CHAT-20261118-NOC"]
    forbidden = forbidden_facts(spec, ctx.scenario_specs)
    good = render(build_meta(spec, "t"), tamil_body(spec))
    assert check(spec, good, forbidden) == []
    pasted = render(
        build_meta(spec, "t"), "\n".join(f"[2026-11-18 22:10] K (NOC): {f}" for f in spec.facts * 3)
    )  # noqa: E501
    problems = check(spec, pasted, forbidden)
    assert any("pasted in English" in p for p in problems)
    assert any("Tamil script" in p for p in problems)
    prose = render(build_meta(spec, "t"), "Just a paragraph.\n" + tamil_body(spec))
    assert any("chat format" in p for p in check(spec, prose, forbidden))


# ------------------------------------------------------------------ generation flow
class FakeGenerator:
    def __init__(self, replies: list[str]) -> None:
        self.replies = replies
        self.prompts: list[str] = []

    async def __call__(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return self.replies[min(len(self.prompts), len(self.replies)) - 1]


def reply(title: str, body: str) -> str:
    return json.dumps({"title": title, "body": body}, ensure_ascii=False)


async def test_valid_first_time(tmp_path, built):
    specs, ctx, _ = built
    spec = specs["SOP-FTTH-07"]
    gen = FakeGenerator([reply("ONT LOS", body_for(spec))])
    result = await generate_doc(spec, ctx, gen, tmp_path, dry_run=False)
    assert (result.status, result.attempts, result.problems) == ("written", 1, [])
    meta, _ = parse((tmp_path / "sop/SOP-FTTH-07.md").read_text(encoding="utf-8"))
    assert meta["title"] == "SOP-FTTH-07 ONT LOS" and meta["reviewed_by"] == ""


async def test_retry_feeds_problems_back(tmp_path, built):
    specs, ctx, _ = built
    spec = specs["TKT-5530"]
    gen = FakeGenerator(["not json", reply("Feeder cut", body_for(spec))])
    result = await generate_doc(spec, ctx, gen, tmp_path, dry_run=False)
    assert (result.status, result.attempts) == ("written", 2)
    assert "none" in gen.prompts[0].split("## Previous attempt")[1][:20]
    assert "bad model output" in gen.prompts[1]


async def test_still_invalid_after_retry_is_failed_but_written(tmp_path, built):
    specs, ctx, _ = built
    spec = specs["TKT-5530"]
    gen = FakeGenerator([reply("x", "nothing useful")])
    result = await generate_doc(spec, ctx, gen, tmp_path, dry_run=False)
    assert result.status == "failed" and result.attempts == 2 and result.problems
    assert (tmp_path / "ticket/TKT-5530.md").exists()  # kept for human review
    assert "failed" in report([result])


async def test_reviewed_file_is_never_overwritten(tmp_path, built):
    specs, ctx, _ = built
    spec = specs["WIKI-02"]
    path = tmp_path / "wiki/WIKI-02.md"
    path.parent.mkdir(parents=True)
    path.write_text(render(build_meta(spec, "x") | {"reviewed_by": "IK"}, "human text"), "utf-8")
    gen = FakeGenerator([reply("new", "new")])
    result = await generate_doc(spec, ctx, gen, tmp_path, dry_run=False)
    assert result.status == "kept-reviewed" and gen.prompts == []
    assert "human text" in path.read_text(encoding="utf-8")


async def test_dry_run_calls_no_model(tmp_path):
    gen = FakeGenerator([reply("x", "y")])
    results = await generate_corpus(SPEC, tmp_path, gen, only={"S01"}, dry_run=True)
    assert {r.status for r in results} == {"dry-run"} and gen.prompts == []
    assert not any(tmp_path.iterdir())


def test_cli_only_s01_writes_its_three_docs(tmp_path, built):
    specs, _, _ = built

    async def gen(prompt: str) -> str:
        doc_id = json.loads(prompt.split("<document>")[1].split("</document>")[0])["doc_id"]
        return reply("t", body_for(specs[doc_id]))

    args = argparse.Namespace(
        spec=SPEC, out=tmp_path, only="S01", dry_run=False, concurrency=2, skip_valid=False
    )
    assert run_corpus(args, gen) == 0
    written = sorted(p.stem for p in tmp_path.rglob("*.md"))
    assert written == ["CHAT-20261118-NOC", "SOP-FTTH-07", "TKT-5521"]


def test_check_mode_validates_files_on_disk(tmp_path, built, capsys):
    from kural.ingest.generate import main

    specs, _, _ = built

    async def gen(prompt: str) -> str:
        doc_id = json.loads(prompt.split("<document>")[1].split("</document>")[0])["doc_id"]
        return reply("t", body_for(specs[doc_id]))

    args = argparse.Namespace(
        spec=SPEC, out=tmp_path, only="S01", dry_run=False, concurrency=2, skip_valid=False
    )
    run_corpus(args, gen)
    with pytest.raises(SystemExit) as done:
        main(["--spec", str(SPEC), "--out", str(tmp_path), "--check"])
    out = capsys.readouterr().out
    assert done.value.code == 1  # the other 40 documents are missing
    assert "ok            SOP-FTTH-07" in out and "missing       WIKI-06" in out


class RateLimited(Exception):
    code = 429


async def test_rate_limit_is_retried_with_backoff_not_counted_as_attempt(tmp_path, built):
    specs, ctx, _ = built
    spec = specs["SOP-FTTH-07"]
    calls = []

    async def gen(prompt: str) -> str:
        calls.append(1)
        if len(calls) < 3:
            raise RateLimited("429 RESOURCE_EXHAUSTED")
        return reply("ONT LOS", body_for(spec))

    result = await generate_doc(spec, ctx, gen, tmp_path, False, delays=(0, 0, 0))
    assert (result.status, result.attempts, len(calls)) == ("written", 1, 3)


async def test_persistent_rate_limit_fails_the_doc_not_the_batch(tmp_path, built):
    specs, ctx, _ = built

    async def gen(prompt: str) -> str:
        raise RateLimited("429")

    result = await generate_doc(specs["WIKI-02"], ctx, gen, tmp_path, False, delays=(0,))
    assert result.status == "failed" and "model unavailable" in result.problems[0]


async def test_other_errors_are_not_retried(tmp_path, built):
    specs, ctx, _ = built

    async def gen(prompt: str) -> str:
        raise PermissionError("403")

    with pytest.raises(PermissionError):
        await generate_doc(specs["WIKI-02"], ctx, gen, tmp_path, False, delays=(0,))


async def test_skip_valid_keeps_good_files(tmp_path, built):
    specs, ctx, _ = built
    spec = specs["SOP-FTTH-07"]
    first = FakeGenerator([reply("ONT LOS", body_for(spec))])
    await generate_doc(spec, ctx, first, tmp_path, False)
    second = FakeGenerator([reply("other", body_for(spec))])
    result = await generate_doc(spec, ctx, second, tmp_path, False, skip_valid=True)
    assert result.status == "kept-valid" and second.prompts == []
