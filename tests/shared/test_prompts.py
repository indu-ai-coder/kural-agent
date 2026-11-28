"""Prompt loader: highest version by default, explicit versions, comment stripping."""

from __future__ import annotations

from pathlib import Path

import pytest

from kural.shared import prompts


def test_load_live_system_defaults_to_highest_version() -> None:
    text = prompts.load("live_system")
    assert not text.lstrip().startswith("<!--")
    assert "Thendral Connect" in text  # v2 (telecom), not v1 (plant)
    assert max(prompts.available_versions("live_system")) >= 2


@pytest.mark.parametrize("version", [1, "1", "v1", "live_system_v1"])
def test_explicit_version_forms(version: object) -> None:
    assert "CHN-1" in prompts.load("live_system", version)  # type: ignore[arg-type]


def test_numeric_ordering_not_lexical(tmp_path: Path) -> None:
    (tmp_path / "demo_v9.md").write_text("<!-- c -->\nnine", encoding="utf-8")
    (tmp_path / "demo_v10.md").write_text("<!-- multi\nline -->\nten", encoding="utf-8")
    assert prompts.available_versions("demo", tmp_path) == [9, 10]
    assert prompts.load("demo", prompts_dir=tmp_path) == "ten\n"


def test_only_leading_comment_is_stripped(tmp_path: Path) -> None:
    (tmp_path / "p_v1.md").write_text("<!-- head -->\nbody <!-- keep -->", encoding="utf-8")
    assert prompts.load("p", prompts_dir=tmp_path) == "body <!-- keep -->\n"


def test_missing_prompt_raises(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        prompts.load("nope", prompts_dir=tmp_path)
    (tmp_path / "x_v1.md").write_text("x", encoding="utf-8")
    with pytest.raises(FileNotFoundError):
        prompts.load("x", "v3", prompts_dir=tmp_path)


def test_bad_version_string() -> None:
    with pytest.raises(ValueError):
        prompts.load("live_system", "latest")


def test_every_prompt_file_loads() -> None:
    names = {p.stem.rsplit("_v", 1)[0] for p in prompts.PROMPTS_DIR.glob("*_v*.md")}
    assert {"live_system", "corpus_generator", "chunk_enricher", "eval_judge"} <= names
    for name in names:
        assert prompts.load(name).strip()
