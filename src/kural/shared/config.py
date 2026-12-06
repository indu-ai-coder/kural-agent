"""Application settings: the only place that reads environment variables (CLAUDE.md §7).

Every variable in the root `.env.example` has a typed field here. Web (`VITE_*`) variables are
deliberately absent: they live in `web/.env` and are read by Vite only.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Typed configuration loaded from the environment and `.env`."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ---- Google Cloud ----
    google_cloud_project: str = "your-project-id"
    google_cloud_location: str = "us-central1"
    run_region: str = "us-central1"

    # ---- Models (IDs chosen at the Day-1 gate; never hard-code them elsewhere) ----
    live_model_id: str = "gemini-3.8-live"  # gate decision 28; fallback 2.5-flash-native-audio
    live_voice_name: str = ""
    vad_silence_ms: int = 500
    embedding_model_id: str = "gemini-embedding-001"
    embedding_dim: int = 768
    # build-time text models live on the global endpoint (decision 33); Live + embeddings use
    # GOOGLE_CLOUD_LOCATION
    text_model_location: str = "global"
    enrich_model_id: str = "gemini-3.8-flash"
    generator_model_id: str = "gemini-3.1-pro-preview"
    judge_model_id: str = "gemini-3.1-pro-preview"

    # ---- Firestore / Firebase ----
    firestore_database: str = "(default)"
    firestore_emulator_host: str | None = None
    firebase_project_id: str = "your-project-id"
    firebase_auth_emulator_host: str | None = None  # local runs only (scripts/ws_cli.py)
    allowed_origins: str = "http://localhost:5173"

    # ---- Actions ----
    sr_backend: Literal["mock", "sheets"] = "mock"
    stock_backend: Literal["mock", "sheets"] = "mock"
    netops_backend: Literal["mock"] = "mock"
    ops_mock_url: str = "http://localhost:8081"
    ops_mock_public_url: str = "http://localhost:8081"
    adapter_timeout_s: float = 3.0
    adapter_write_timeout_s: float = 5.0  # writes (SR create, remote fix): one retry, same key
    idempotency_wait_s: float = 10.0  # ops-mock: a same-key request waits this long for the first
    tool_timeout_s: float = 3.0
    write_tool_timeout_s: float = 15.0  # propose_* / confirm_action (write + post-check)
    write_recheck_s: float = 10.0  # after two uncertain writes, re-check (same key) this often
    write_rechecks: int = 3  # ... this many times before asking the engineer (decision 47)
    sheets_spreadsheet_id: str = ""
    sheets_sr_range: str = "ServiceRequests!A1:O"
    sheets_stock_range: str = "VanStock!A1:G"

    # ---- Guard / retrieval / runtime ----
    pending_action_ttl_s: int = 120
    max_writes_per_session: int = 5
    retrieval_top_k: int = 5
    retrieval_min_score: float = 0.55
    retrieval_timeout_s: float = 4.0
    related_incidents_max: int = 2  # cabinet chats/tickets added to get_service (decision 41)
    related_incidents_max_age_days: int = 90  # vs the newest chat/ticket date (decision 42)
    store_transcripts: bool = True
    log_level: LogLevel = "INFO"
    prompt_live_system: str = "live_system_v8"

    # ---- Cost estimate rates, USD per 1M tokens ----
    price_audio_in_per_m: float = 3.00
    price_audio_out_per_m: float = 12.00
    price_text_in_per_m: float = 0.50
    price_text_out_per_m: float = 2.00
    metrics_finalize_grace_s: float = 2.0  # a turn is closed after this much quiet (T13)
    metrics_speech_peak: int = 1000  # PCM16 peak that counts as speech (user speech end)

    # ---- Stretch features ----
    enable_field_notes: bool = False

    @property
    def allowed_origins_list(self) -> list[str]:
        """ALLOWED_ORIGINS split on commas, blanks removed."""
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    def export_emulator_env(self) -> None:
        """Expose FIRESTORE_EMULATOR_HOST to Google client libraries that read the process env.

        The Firestore client only looks at the process environment, so a value that came from
        `.env` must be copied there. This is the single sanctioned write to os.environ.
        """
        if self.firestore_emulator_host:
            os.environ["FIRESTORE_EMULATOR_HOST"] = self.firestore_emulator_host
        if self.firebase_auth_emulator_host:  # firebase-admin reads it from the process env
            os.environ["FIREBASE_AUTH_EMULATOR_HOST"] = self.firebase_auth_emulator_host


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide Settings (cached; clear with get_settings.cache_clear())."""
    return Settings()
