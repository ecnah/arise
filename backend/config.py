from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parent.parent
BACKEND_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Google Gemini (primary AI engine when configured)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.1-flash-lite"

    # OpenAI (optional — ARISE works cleanly in Hybrid Local mode without a key)
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_tts_model: str = "tts-1"
    openai_stt_model: str = "whisper-1"

    # Supabase (modern Publishable / Secret / JWKS + legacy service_role alias)
    supabase_url: str = ""
    supabase_publishable_key: str = ""
    supabase_secret_key: str = ""
    supabase_jwks_url: str = ""
    supabase_service_role_key: str = ""

    # Local storage & server
    sqlite_path: str = str(BACKEND_DIR / "data" / "arise.db")
    reports_dir: str = str(BACKEND_DIR / "data" / "reports")
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"

    # Default local user id (used in single-user local mode or when unauthenticated)
    default_user_id: str = "00000000-0000-0000-0000-000000000001"

    @property
    def gemini_enabled(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())

    @property
    def openai_enabled(self) -> bool:
        return bool(self.openai_api_key and self.openai_api_key.strip().startswith("sk-"))

    @property
    def active_engine_mode(self) -> str:
        if self.gemini_enabled:
            return "gemini"
        if self.openai_enabled:
            return "openai"
        return "hybrid_local"

    @property
    def effective_supabase_secret(self) -> str:
        return self.supabase_secret_key.strip() or self.supabase_service_role_key.strip()

    @property
    def effective_supabase_jwks_url(self) -> str:
        if self.supabase_jwks_url.strip():
            return self.supabase_jwks_url.strip()
        if self.supabase_url.strip():
            return self.supabase_url.rstrip("/") + "/auth/v1/.well-known/jwks.json"
        return ""

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.supabase_url.strip() and self.effective_supabase_secret)

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def resolved_sqlite_path(self) -> Path:
        if os.environ.get("VERCEL"):
            p = Path("/tmp/arise_data/arise.db")
            p.parent.mkdir(parents=True, exist_ok=True)
            return p
        p = Path(self.sqlite_path)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def resolved_reports_dir(self) -> Path:
        if os.environ.get("VERCEL"):
            p = Path("/tmp/arise_data/reports")
            p.mkdir(parents=True, exist_ok=True)
            return p
        p = Path(self.reports_dir)
        if not p.is_absolute():
            p = ROOT_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p


settings = Settings()
