"""Corpus generation (T04b): one GENERATOR_MODEL_ID call per document spec, validated.

For each spec: skip if a human has reviewed the file; otherwise fill prompts/corpus_generator
(latest version), ask for JSON {title, body}, build the front matter in code, check the
front matter, every must_contain fact and leaks of other documents' facts, retry once with the
problems fed back, and write the file. --dry-run builds every prompt but calls no model.
Failures are reported, not hidden (a failed document is still written, for human review).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from kural.ingest.corpus_docs import (
    MIN_TAMIL_SHARE,
    doc_path,
    fact_status,
    front_matter_errors,
    is_leak,
    is_reviewed,
    parse,
    pasted_english,
    render,
    tamil_share,
)
from kural.ingest.corpus_spec import DocSpec, all_specs, forbidden_facts, scenario_specs
from kural.ingest.seed_data import build_all, load_scenarios
from kural.shared import prompts

PROMPT_NAME = "corpus_generator"
RETRYABLE_CODES = {429, 500, 502, 503, 504}  # rate limit / server errors: wait and retry
BACKOFF_S = (10.0, 20.0, 40.0, 80.0)
Generate = Callable[[str], Awaitable[str]]  # prompt -> raw JSON text


class GeneratedDoc(BaseModel):
    """What the model returns."""

    title: str
    body: str


@dataclass
class DocResult:
    """Outcome for one document."""

    doc_id: str
    status: str  # written | dry-run | kept-reviewed | failed
    attempts: int = 0
    problems: list[str] = field(default_factory=list)


def build_meta(spec: DocSpec, title: str) -> dict[str, Any]:
    """Front matter from the spec (metadata is never left to the model)."""
    title = title.strip()
    if not title.startswith(spec.doc_id):
        title = f"{spec.doc_id} {title}"
    return {
        "doc_id": spec.doc_id,
        "source_type": spec.source_type,
        "title": title,
        "lang": spec.lang,
        "service_tags": spec.service_tags,
        "cabinet_ids": spec.cabinet_ids,
        "uri": f"kb://{spec.source_type}/{spec.doc_id}",
        "scenario_ids": spec.scenario_ids,
        "reviewed_by": "",
    }


def check(spec: DocSpec, text: str, forbidden: list[str]) -> list[str]:
    """All problems with a rendered document (empty = valid)."""
    try:
        meta, body = parse(text)
    except ValueError as exc:
        return [str(exc)]
    problems = front_matter_errors(meta, spec.doc_id)
    for fact in spec.facts:
        ok, missing = fact_status(fact, body, spec.lang)
        if not ok:
            problems.append(f"missing fact {fact[:60]!r}: {missing}")
    problems += [f"leaked fact {f[:60]!r}" for f in forbidden if is_leak(f, body)]
    if spec.lang == "ta":
        problems += [
            f"fact pasted in English, write it in Tamil: {f[:60]!r}"
            for f in spec.facts
            if pasted_english(f, body)
        ]
        if (share := tamil_share(body)) < MIN_TAMIL_SHARE:
            problems.append(f"only {share:.0%} Tamil script (need {MIN_TAMIL_SHARE:.0%})")
    if spec.source_type == "chat":
        lines = [ln for ln in body.splitlines() if ln.strip()]
        bad = [ln for ln in lines if not ln.lstrip().startswith("[")]
        if len(lines) < 5 or bad:
            problems.append(
                f"chat format: {len(lines)} lines, {len(bad)} not '[date time] Name (team): …'"
            )  # noqa: E501
    return problems


def fill_prompt(template: str, values: dict[str, str]) -> str:
    """Replace {{name}} placeholders; fail if any is left."""
    for name, value in values.items():
        template = template.replace("{{" + name + "}}", value)
    if "{{" in template:
        raise ValueError("unfilled placeholder in corpus prompt")
    return template


@dataclass
class Context:
    """Shared, compact inputs for every prompt."""

    template: str
    services_json: str
    stock_json: str
    rules_json: str
    scenario_specs: list[DocSpec]


def make_context(spec_path: Path) -> tuple[list[DocSpec], Context, list[dict]]:
    """Specs for all documents plus the prompt context, built from the spec and the seed."""
    scenarios = load_scenarios(spec_path)
    seed = build_all(spec_path)
    services = {s["service_id"]: s for s in seed["services"]}
    compact_services = [
        {k: s[k] for k in ("service_id", "service_type", "area", "cabinet_id")}
        for s in seed["services"]
    ]
    compact_stock = [
        {k: r[k] for k in ("part_no", "name", "location", "qty")} for r in seed["van_stock"]
    ]
    ctx = Context(
        template=prompts.load(PROMPT_NAME),
        services_json=json.dumps(compact_services, ensure_ascii=False),
        stock_json=json.dumps(compact_stock, ensure_ascii=False),
        rules_json=json.dumps(seed["diag_rules"]),
        scenario_specs=scenario_specs(scenarios, services),
    )
    return all_specs(scenarios, services), ctx, scenarios


def prompt_for(spec: DocSpec, ctx: Context, feedback: str = "none") -> str:
    """The filled prompt for one document."""
    forbidden = forbidden_facts(spec, ctx.scenario_specs)
    return fill_prompt(
        ctx.template,
        {
            "doc_spec_json": json.dumps(spec.prompt_view(), ensure_ascii=False, indent=1),
            "forbidden_json": json.dumps(forbidden, ensure_ascii=False, indent=1),
            "services_json": ctx.services_json,
            "van_stock_json": ctx.stock_json,
            "diag_rules_json": ctx.rules_json,
            "retry_feedback": feedback,
        },
    )


class ModelUnavailable(Exception):
    """The model kept returning rate-limit or server errors."""


async def call_with_backoff(
    generate: Generate, prompt: str, delays: tuple[float, ...] = BACKOFF_S
) -> str:
    """Call the model; on 429/5xx wait and retry (these are not validation attempts)."""
    for delay in (*delays, None):
        try:
            return await generate(prompt)
        except Exception as exc:  # google.genai errors carry an HTTP `code`
            if getattr(exc, "code", None) not in RETRYABLE_CODES:
                raise
            if delay is None:
                raise ModelUnavailable(f"{exc.code} after {len(delays)} retries") from exc
            await asyncio.sleep(delay)
    raise AssertionError("unreachable")


async def generate_doc(
    spec: DocSpec,
    ctx: Context,
    generate: Generate,
    out_dir: Path,
    dry_run: bool,
    skip_valid: bool = False,
    delays: tuple[float, ...] = BACKOFF_S,
) -> DocResult:
    """Generate, validate (retry once with feedback) and write one document."""
    path = doc_path(out_dir, spec.source_type, spec.doc_id)
    if is_reviewed(path):
        return DocResult(spec.doc_id, "kept-reviewed")
    if skip_valid and path.is_file():
        existing = path.read_text(encoding="utf-8")
        if not check(spec, existing, forbidden_facts(spec, ctx.scenario_specs)):
            return DocResult(spec.doc_id, "kept-valid")
    if dry_run:  # no model calls: just prove every prompt can be built
        size = len(prompt_for(spec, ctx))
        return DocResult(
            spec.doc_id, "dry-run", 0, [f"prompt {size} chars, {len(spec.facts)} facts"]
        )
    forbidden = forbidden_facts(spec, ctx.scenario_specs)
    best: tuple[list[str], str] | None = None
    feedback = "none"
    attempts = 0
    for _ in range(2):
        attempts += 1
        try:
            raw = await call_with_backoff(generate, prompt_for(spec, ctx, feedback), delays)
            doc = GeneratedDoc.model_validate_json(raw)
            text = render(build_meta(spec, doc.title), doc.body)
            problems = check(spec, text, forbidden)
        except (ValidationError, ValueError) as exc:
            text, problems = "", [f"bad model output: {str(exc)[:200]}"]
        except ModelUnavailable as exc:
            text, problems = "", [f"model unavailable: {exc}"]
        if best is None or len(problems) < len(best[0]):
            best = (problems, text)
        if not problems:
            break
        feedback = "\n".join(f"- {p}" for p in problems)
    problems, text = best
    if text:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    status = "failed" if problems else "written"
    return DocResult(spec.doc_id, status, attempts, problems)


async def generate_corpus(
    spec_path: Path,
    out_dir: Path,
    generate: Generate,
    only: set[str] | None = None,
    dry_run: bool = False,
    concurrency: int = 2,
    skip_valid: bool = False,
) -> list[DocResult]:
    """Generate every document (or only those of the given scenarios)."""
    specs, ctx, _ = make_context(spec_path)
    if only:
        specs = [s for s in specs if only & set(s.scenario_ids)]
    gate = asyncio.Semaphore(concurrency)

    async def one(spec: DocSpec) -> DocResult:
        async with gate:
            return await generate_doc(spec, ctx, generate, out_dir, dry_run, skip_valid)

    return list(await asyncio.gather(*(one(s) for s in specs)))


def check_corpus(spec_path: Path, out_dir: Path) -> list[DocResult]:
    """Re-validate the files on disk (no model calls), e.g. after a human edit."""
    specs, ctx, _ = make_context(spec_path)
    results = []
    for spec in specs:
        path = doc_path(out_dir, spec.source_type, spec.doc_id)
        if not path.is_file():
            results.append(DocResult(spec.doc_id, "missing"))
            continue
        problems = check(
            spec, path.read_text(encoding="utf-8"), forbidden_facts(spec, ctx.scenario_specs)
        )  # noqa: E501
        status = "failed" if problems else ("ok-reviewed" if is_reviewed(path) else "ok")
        results.append(DocResult(spec.doc_id, status, 0, problems))
    return results


def report(results: list[DocResult]) -> str:
    """Human-readable validation report."""
    lines = []
    for r in sorted(results, key=lambda r: r.doc_id):
        lines.append(f"{r.status:<13} {r.doc_id:<20} attempts={r.attempts}")
        lines += [f"    - {p}" for p in r.problems]
    counts: dict[str, int] = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    lines.append("summary: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return "\n".join(lines)


def gemini_generator(model_id: str, project: str, location: str) -> Generate:
    """Generate function backed by Gemini on Vertex AI (JSON mode)."""
    from google import genai
    from google.genai import types

    client = genai.Client(vertexai=True, project=project, location=location)
    config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=GeneratedDoc,
        temperature=0.7,
    )

    async def generate(prompt: str) -> str:
        resp = await client.aio.models.generate_content(
            model=model_id, contents=prompt, config=config
        )
        return resp.text or ""

    return generate
