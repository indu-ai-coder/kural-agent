"""Tool declarations for the Live session + the dispatcher interface (T10; T11 implements it).

Declarations come only from contracts/tools.json (and tools_stretch.json when
ENABLE_FIELD_NOTES=true). Models sometimes prefix tool names with a made-up namespace
(`default_api:`, `thinker:`; Day-1 spike), so names are normalised before dispatch.
"""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from google.genai import types

from kural.shared.config import Settings

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts"


def load_declarations(settings: Settings, contracts: Path = CONTRACTS) -> list[types.Tool]:
    """One Tool with every function declaration from the contract files."""
    files = ["tools.json"] + (["tools_stretch.json"] if settings.enable_field_notes else [])
    decls = []
    for name in files:
        data = json.loads((contracts / name).read_text(encoding="utf-8"))
        decls += [
            types.FunctionDeclaration.model_validate(d) for d in data["function_declarations"]
        ]
    return [types.Tool(function_declarations=decls)]


def tool_name(raw: str | None) -> str:
    """Tool name without any `namespace:` prefix the model added."""
    return (raw or "").rsplit(":", 1)[-1]


@dataclass
class TurnContext:
    """What a tool handler may need about the current session and turn."""

    session_id: str
    turn: int
    uid_hash: str
    latest_user_transcript: str = ""
    citations: list[str] = field(default_factory=list)  # chunk IDs returned this turn
    tool_ms: dict[str, float] = field(default_factory=dict)  # per tool, this turn
    retrieval: dict[str, float] = field(default_factory=dict)  # embed/knn/total ms
    emit: Callable[[Any], Awaitable[None]] | None = None  # send an event to the client
    note: Callable[[str], Awaitable[None]] | None = None  # a relay note to the model (later)
    readbacks: list[str] = field(default_factory=list)  # guard read-backs proposed this turn
    metrics: Any = None  # TurnRecorder for this turn (T13): tools, retrieval, adapter time


class ToolDispatcher(Protocol):
    """Runs one function call and returns the FunctionResponse payload (never raises)."""

    async def handle(self, name: str, args: dict[str, Any], ctx: TurnContext) -> dict[str, Any]: ...


class StubDispatcher:
    """Placeholder until T11: every tool answers `not_implemented`."""

    async def handle(self, name: str, args: dict[str, Any], ctx: TurnContext) -> dict[str, Any]:
        return {
            "error": "not_implemented",
            "instruction": "Tell the user you can't check that yet.",
        }
