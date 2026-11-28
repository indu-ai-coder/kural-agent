"""Load versioned prompts from /prompts/<name>_vN.md (CLAUDE.md §7: no prompt text in Python)."""

from __future__ import annotations

import re
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parents[3] / "prompts"
_LEADING_COMMENT = re.compile(r"\A\s*<!--.*?-->\s*", re.DOTALL)


def available_versions(name: str, prompts_dir: Path | None = None) -> list[int]:
    """Sorted version numbers that exist for a prompt name."""
    folder = prompts_dir or PROMPTS_DIR
    pattern = re.compile(rf"^{re.escape(name)}_v(\d+)\.md$")
    found = (pattern.match(p.name) for p in folder.glob(f"{name}_v*.md"))
    return sorted(int(m.group(1)) for m in found if m)


def _version_number(name: str, version: str | int) -> int:
    """Accept 2, "2", "v2" or "live_system_v2"."""
    text = str(version)
    if text.startswith(f"{name}_"):
        text = text[len(name) + 1 :]
    text = text.removeprefix("v")
    if not text.isdigit():
        raise ValueError(f"bad prompt version {version!r} for {name!r}")
    return int(text)


def load(name: str, version: str | int | None = None, prompts_dir: Path | None = None) -> str:
    """Return the prompt text without its leading HTML comment.

    `version` defaults to the highest vN on disk. Raises FileNotFoundError if none exists.
    """
    folder = prompts_dir or PROMPTS_DIR
    if version is None:
        versions = available_versions(name, folder)
        if not versions:
            raise FileNotFoundError(f"no prompt files for {name!r} in {folder}")
        number = versions[-1]
    else:
        number = _version_number(name, version)
    path = folder / f"{name}_v{number}.md"
    if not path.is_file():
        raise FileNotFoundError(path)
    return _LEADING_COMMENT.sub("", path.read_text(encoding="utf-8"), count=1).strip() + "\n"
