"""T03: one real tool declaration (search_knowledge from contracts/tools.json) + canned results.

The three chunks are the S01 hero scenario from data/spec/scenarios.example.yaml:
SOP-FTTH-07 (English, safety + LOS checks), the Tamil NOC night-shift chat about cabinet CAB-C14,
and ticket TKT-5521. They are validated against the shared `SearchKnowledgeResult` model, so
the spike exercises the same result shape the real retriever (T06) will return.
"""

from __future__ import annotations

import json
from pathlib import Path

from google.genai import types
from pydantic import ValidationError

from kural.shared.models import SearchKnowledgeArgs, SearchKnowledgeResult, SearchResultItem

TOOLS_JSON = Path(__file__).resolve().parents[1] / "contracts" / "tools.json"
SPIKE_TOOLS = ("search_knowledge",)

S01_CHUNKS = [
    SearchResultItem(
        chunk_id="SOP-FTTH-07#002",
        source_type="sop",
        title="SOP-FTTH-07 ONT LOS / no optical signal",
        lang="en",
        snippet=(
            "Ladder and height safety first; never look into a fibre end or connector. "
            "Red LOS LED means no optical signal at the ONT; measure power at the drop. "
            "Below -27 dBm is a low-power fault; below -30 dBm treat as LOS and check the "
            "cabinet splitter before re-terminating."
        ),
        safety_critical=True,
    ),
    SearchResultItem(
        chunk_id="CHAT-20261118-NOC#001",
        source_type="chat",
        title="NOC night-shift chat, 18 Nov: CAB-C14 splitter alarm",
        lang="ta",
        snippet=(
            "NOC night shift-ல 22:40-க்கு CAB-C14-ல splitter alarm வந்துச்சு, 9 customers "
            "LOS-ல இருக்காங்க. காலையில fibre team C-14 splitter-ஐ check பண்ணச் சொல்லியாச்சு; "
            "இன்னும் SR raise பண்ணல."
        ),
    ),
    SearchResultItem(
        chunk_id="TKT-5521#001",
        source_type="ticket",
        title="TKT-5521 CAB-C14 multiple LOS (August)",
        lang="en",
        snippet=(
            "Same symptom on CAB-C14 in August; root cause failed 1x8 splitter port; "
            "replaced splitter; 2 h outage."
        ),
    ),
]


def load_declarations(names: tuple[str, ...] = SPIKE_TOOLS) -> list[types.Tool]:
    """Function declarations for `names`, read from contracts/tools.json (source of truth)."""
    data = json.loads(TOOLS_JSON.read_text(encoding="utf-8"))
    decls = [
        types.FunctionDeclaration.model_validate(d)
        for d in data["function_declarations"]
        if d["name"] in names
    ]
    missing = set(names) - {d.name for d in decls}
    if missing:
        raise KeyError(f"not in {TOOLS_JSON.name}: {sorted(missing)}")
    return [types.Tool(function_declarations=decls)]


def search_knowledge(args: dict) -> dict:
    """Canned S01 results; args are validated so a malformed call shows up in the log."""
    try:
        parsed = SearchKnowledgeArgs.model_validate(args)
    except ValidationError as exc:
        return {"error": "invalid arguments", "detail": exc.errors(include_url=False)[:3]}
    print(
        f"    [tool] search_knowledge query_original={parsed.query_original!r} "
        f"query_en={parsed.query_en!r} service_id={parsed.service_id!r}",
        flush=True,
    )
    return SearchKnowledgeResult(results=S01_CHUNKS).model_dump(exclude_none=True)


def tool_name(raw: str | None) -> str:
    """Tool name without a namespace prefix.

    gemini-3.8-live prefixes names with a namespace it makes up: `default_api:` (T02),
    `thinker:` and `thendral_connect:` (v3 runs), so strip anything up to the last colon.
    """
    return (raw or "").rsplit(":", 1)[-1]


def handle_tool_call(call: types.FunctionCall) -> dict:
    """Dispatch a Live function call; only search_knowledge exists in the spike."""
    if tool_name(call.name) == "search_knowledge":
        return search_knowledge(dict(call.args or {}))
    return {"error": f"tool {call.name!r} is not available in the spike"}
