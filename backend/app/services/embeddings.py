from __future__ import annotations

import hashlib
import logging
import math
import re
import threading
from pathlib import Path
from typing import Sequence

from .textutil import meaningful_tokens, words

logger = logging.getLogger("blackbox.embeddings")


class EmbeddingUnavailable(RuntimeError):
    pass


class HashEmbedder:
    """Deterministic, dependency-free fallback embedder (feature hashing).

    It is not a replacement for sentence-transformers semantically, but it provides
    useful lexical similarity, keeps tests fast and lets the app run on machines where
    the local model cannot be downloaded. The UI reports which backend is active.
    """

    name = "hash"

    def __init__(self, dim: int = 384):
        self.dim = dim

    def _features(self, text: str) -> dict[str, float]:
        toks = meaningful_tokens(text) or words(text)
        feats: dict[str, float] = {}
        for t in toks:
            feats[t] = feats.get(t, 0.0) + 1.0
            # simple character trigrams help with morphology (page/paging/paged)
            if len(t) >= 5:
                padded = f"^{t}$"
                for i in range(len(padded) - 2):
                    gram = padded[i : i + 3]
                    feats[f"~{gram}"] = feats.get(f"~{gram}", 0.0) + 0.35
        for a, b in zip(toks, toks[1:]):
            feats[f"{a}_{b}"] = feats.get(f"{a}_{b}", 0.0) + 0.6
        return feats

    def embed(self, text: str) -> list[float]:
        vec = [0.0] * self.dim
        for feat, weight in self._features(text).items():
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dim
            sign = 1.0 if digest[4] & 1 else -1.0
            vec[idx] += sign * weight
        norm = math.sqrt(sum(v * v for v in vec))
        if norm == 0:
            return vec
        return [v / norm for v in vec]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self.embed(t) for t in texts]


class SentenceTransformerEmbedder:
    name = "sentence_transformers"

    def __init__(self, model_name: str, cache_dir: Path):
        from sentence_transformers import SentenceTransformer  # lazy, heavy

        self.model_name = model_name
        cache_dir.mkdir(parents=True, exist_ok=True)
        self.model = SentenceTransformer(model_name, cache_folder=str(cache_dir), device="cpu")
        getter = getattr(self.model, "get_embedding_dimension", None) or self.model.get_sentence_embedding_dimension
        self.dim = int(getter())

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        arr = self.model.encode(
            list(texts),
            batch_size=32,
            show_progress_bar=False,
            normalize_embeddings=True,
            convert_to_numpy=True,
        )
        return [list(map(float, row)) for row in arr]

    def embed(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


class EmbeddingService:
    def __init__(self, settings, dim: int = 384):
        self._setting = (settings.embedding_backend or "auto").lower()
        self._model_name = settings.embedding_model
        self._cache_dir = Path(settings.cache_dir) / "embedding"
        self._dim = dim
        self._lock = threading.Lock()
        self._impl: HashEmbedder | SentenceTransformerEmbedder | None = None
        self._fallback_reason: str | None = None
        if self._setting == "hash":
            self._impl = HashEmbedder(dim)

    def _ensure(self):
        if self._impl is not None:
            return self._impl
        with self._lock:
            if self._impl is not None:
                return self._impl
            if self._setting in ("auto", "sentence_transformers"):
                try:
                    self._impl = SentenceTransformerEmbedder(self._model_name, self._cache_dir)
                    logger.info("Loaded sentence-transformers model %s", self._model_name)
                    return self._impl
                except Exception as exc:  # missing package, offline, model error
                    self._fallback_reason = f"{type(exc).__name__}: {exc}"
                    logger.warning("sentence-transformers unavailable, using hash fallback: %s", self._fallback_reason)
                    if self._setting == "sentence_transformers":
                        raise EmbeddingUnavailable(self._fallback_reason) from exc
            self._impl = HashEmbedder(self._dim)
            return self._impl

    @property
    def backend(self) -> str:
        impl = self._impl
        if impl is not None:
            return impl.name
        if self._setting == "hash" or self._fallback_reason is not None:
            return "hash"
        # "auto" / "sentence_transformers": the local model is the intended backend; it
        # loads on first use (warmed up in the background at startup).
        return "sentence_transformers"

    def warmup(self) -> str:
        """Load the embedding backend ahead of the first request. Never raises."""
        try:
            self._ensure()
        except Exception as exc:  # explicit sentence_transformers unavailable
            logger.warning("Embedding warmup failed: %s", exc)
        return self.backend

    @property
    def ready(self) -> bool:
        return self._impl is not None

    @property
    def dim(self) -> int:
        return getattr(self._impl, "dim", self._dim)

    @property
    def fallback_reason(self) -> str | None:
        return self._fallback_reason

    @property
    def min_similarity(self) -> float:
        """Calibrated cosine floor below which a semantic-only hit is treated as noise.

        Measured on the demo corpus: MiniLM scores unrelated queries around 0.12-0.21 and
        relevant ones above 0.5; the feature-hashing fallback peaks near 0.15 for nonsense
        and reaches ~0.3-0.45 for lexical matches.
        """
        return 0.22 if self.backend == "hash" else 0.30

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        impl = self._ensure()
        return impl.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        impl = self._ensure()
        return impl.embed(text)


def cosine(a: Sequence[float], b: Sequence[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    da = math.sqrt(sum(x * x for x in a))
    db = math.sqrt(sum(y * y for y in b))
    if da == 0 or db == 0:
        return 0.0
    return num / (da * db)


def vector_to_blob(vec: Sequence[float]) -> bytes:
    import struct

    return struct.pack(f"<{len(vec)}f", *vec)


def blob_to_vector(blob: bytes) -> list[float]:
    import struct

    n = len(blob) // 4
    return list(struct.unpack(f"<{n}f", blob))


_ = re  # keep import for potential normalization utilities
