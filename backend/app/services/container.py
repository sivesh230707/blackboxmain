from __future__ import annotations

import logging
from typing import Any

from ..config import Settings
from ..db import Database
from .embeddings import EmbeddingService
from .events import EventHub
from .providers import ProviderRegistry
from .stt import TranscriptionService
from .vector_store import VectorStore, build_vector_store

logger = logging.getLogger("blackbox.runtime")


class Runtime:
    """Service container attached to app.state.rt."""

    def __init__(self, settings: Settings, *, db: Database | None = None):
        self.settings = settings
        settings.ensure_dirs()
        self.db = db or Database(settings.db_path)
        self.embeddings = EmbeddingService(settings, dim=settings.embedding_dim)
        self.vectors: VectorStore = build_vector_store(settings.chroma_path, self.db, settings.vector_backend)
        self.stt = TranscriptionService(settings)
        self.providers = ProviderRegistry(settings)
        loaded = self.db.get_setting("provider_overrides", {}) or {}
        self.providers.load_overrides(loaded)
        self.events = EventHub()
        self.worker = None  # set by jobs.JobWorker
        self.last_vision_is_demo: bool | None = None
        self.last_llm_is_demo: bool | None = None

    def save_provider_overrides(self) -> None:
        self.db.set_setting("provider_overrides", self.providers.export_overrides())

    def health_providers(self) -> tuple[dict[str, str], bool]:
        llm = self.providers.resolve_llm()
        vision = self.providers.resolve_vision()
        active = {
            "llm_requested": llm.requested,
            "llm_active": "demo" if llm.is_demo else llm.requested,
            "vision_requested": vision.requested,
            "vision_active": "demo" if vision.is_demo else vision.requested,
        }
        return active, bool(llm.is_demo or vision.is_demo)

    def vector_count(self) -> int:
        try:
            return self.vectors.count()
        except Exception:
            return 0
