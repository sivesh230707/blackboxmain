from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_data_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        return Path(appdata) / "Blackbox"
    return Path.home() / ".blackbox"


class Settings(BaseSettings):
    """Runtime configuration. Every field can be overridden by a BLACKBOX_* env var."""

    model_config = SettingsConfigDict(
        env_prefix="BLACKBOX_",
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    data_dir: Path = _default_data_dir()
    host: str = "127.0.0.1"
    port: int = 8765
    log_level: str = "info"
    dev_mode: bool = False
    version: str = "1.0.0"

    # AI configuration
    vision_provider: str = "gemini"  # gemini | openai | anthropic | demo
    llm_provider: str = "gemini"
    allow_demo_fallback: bool = True
    gemini_model: str = "gemini-2.5-flash"
    openai_model: str = "gpt-4o-mini"
    anthropic_model: str = "claude-3-5-sonnet-latest"
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None

    whisper_model: str = "tiny.en"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    stt_backend: str = "auto"  # auto | faster_whisper | demo

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_backend: str = "auto"  # auto | sentence_transformers | hash
    embedding_dim: int = 384
    vector_backend: str = "auto"  # auto | chroma | sqlite

    auto_summary: bool = True
    rag_top_k: int = 10
    rag_min_similarity: float = 0.28
    max_upload_mb: int = 64
    simulation_step_seconds: float = 1.1
    model_download_allowed: bool = True
    photos_dir: str = r"C:\Users\sives\photos"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "blackbox.db"

    @property
    def chroma_path(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def cache_dir(self) -> Path:
        return self.data_dir / "cache"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def photos_dir_path(self) -> Path:
        return Path(self.photos_dir)

    def ensure_dirs(self) -> None:
        for path in (
            self.data_dir,
            self.uploads_dir,
            self.models_dir,
            self.cache_dir,
            self.logs_dir,
        ):
            path.mkdir(parents=True, exist_ok=True)

    def env_key(self, provider: str) -> str | None:
        return {
            "gemini": self.gemini_api_key,
            "openai": self.openai_api_key,
            "anthropic": self.anthropic_api_key,
        }.get(provider)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
