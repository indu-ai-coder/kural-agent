"""Settings: defaults, env override, parity with .env.example."""

from __future__ import annotations

import os
import re
from pathlib import Path

import pytest
from pydantic import ValidationError

from kural.shared.config import Settings, get_settings


def _example_keys(path: Path) -> set[str]:
    pattern = re.compile(r"^#?\s*([A-Z][A-Z0-9_]+)=")
    keys = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        match = pattern.match(line)
        if match:
            keys.add(match.group(1))
    return keys


def test_every_env_example_key_has_a_setting(repo_root: Path) -> None:
    example = _example_keys(repo_root / ".env.example")
    fields = {name.upper() for name in Settings.model_fields}
    assert example == fields


def test_no_web_variables_in_settings() -> None:
    assert not [f for f in Settings.model_fields if f.startswith("vite")]


def test_defaults(clean_env: pytest.MonkeyPatch) -> None:
    s = Settings(_env_file=None)
    assert s.sr_backend == "mock"
    assert s.netops_backend == "mock"
    assert s.prompt_live_system == "live_system_v8"
    assert s.live_model_id == "gemini-3.8-live"
    assert s.pending_action_ttl_s == 120
    assert s.store_transcripts is True
    assert s.firestore_emulator_host is None


def test_env_override(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("SR_BACKEND", "sheets")
    clean_env.setenv("RETRIEVAL_TOP_K", "8")
    clean_env.setenv("STORE_TRANSCRIPTS", "false")
    s = Settings(_env_file=None)
    assert (s.sr_backend, s.retrieval_top_k, s.store_transcripts) == ("sheets", 8, False)


def test_invalid_backend_rejected(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("NETOPS_BACKEND", "sheets")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_unknown_env_file_keys_are_ignored(tmp_path: Path, clean_env: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("JIRA_BASE_URL=x\nLOG_LEVEL=DEBUG\n", encoding="utf-8")
    assert Settings(_env_file=env_file).log_level == "DEBUG"


def test_allowed_origins_list(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.setenv("ALLOWED_ORIGINS", "http://a.test, https://b.test ,")
    assert Settings(_env_file=None).allowed_origins_list == ["http://a.test", "https://b.test"]


def test_export_emulator_env(clean_env: pytest.MonkeyPatch) -> None:
    clean_env.delenv("FIRESTORE_EMULATOR_HOST", raising=False)
    Settings(_env_file=None, firestore_emulator_host="localhost:8085").export_emulator_env()
    assert os.environ["FIRESTORE_EMULATOR_HOST"] == "localhost:8085"


def test_get_settings_is_cached(clean_env: pytest.MonkeyPatch) -> None:
    assert get_settings() is get_settings()
