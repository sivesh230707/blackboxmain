from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Sequence

from ..db import Database
from .embeddings import blob_to_vector, cosine, vector_to_blob

logger = logging.getLogger("blackbox.vectors")


class VectorStore(ABC):
    name: str = "base"

    @abstractmethod
    def upsert(self, items: Sequence[tuple[str, Sequence[float], dict[str, Any]]]) -> None: ...

    @abstractmethod
    def delete_lecture(self, lecture_id: str) -> None: ...

    @abstractmethod
    def delete_ids(self, ids: Sequence[str]) -> None: ...

    @abstractmethod
    def query(
        self, embedding: Sequence[float], top_k: int = 20, lecture_id: str | None = None
    ) -> list[tuple[str, float]]: ...

    @abstractmethod
    def count(self) -> int: ...


class ChromaVectorStore(VectorStore):
    name = "chroma"

    def __init__(self, path: Path):
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        path.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=str(path),
            settings=ChromaSettings(anonymized_telemetry=False, allow_reset=True),
        )
        self._collection = self._client.get_or_create_collection(
            name="lecture_chunks",
            metadata={"hnsw:space": "cosine"},
        )

    def upsert(self, items: Sequence[tuple[str, Sequence[float], dict[str, Any]]]) -> None:
        if not items:
            return
        ids = [i[0] for i in items]
        embeddings = [[float(x) for x in i[1]] for i in items]
        metadatas = []
        for _, _, meta in items:
            clean = {}
            for k, v in meta.items():
                if v is None:
                    continue
                if isinstance(v, (str, int, float, bool)):
                    clean[k] = v
                else:
                    clean[k] = str(v)
            metadatas.append(clean)
        self._collection.upsert(ids=ids, embeddings=embeddings, metadatas=metadatas)

    def delete_lecture(self, lecture_id: str) -> None:
        try:
            self._collection.delete(where={"lecture_id": lecture_id})
        except Exception as exc:  # collection may be empty
            logger.debug("Chroma delete skipped: %s", exc)

    def delete_ids(self, ids: Sequence[str]) -> None:
        ids = [i for i in ids if i]
        if not ids:
            return
        try:
            self._collection.delete(ids=ids)
        except Exception as exc:
            logger.debug("Chroma delete-by-id skipped: %s", exc)

    def query(
        self, embedding: Sequence[float], top_k: int = 20, lecture_id: str | None = None
    ) -> list[tuple[str, float]]:
        total = self._collection.count()
        if total == 0:
            return []
        n = max(1, min(top_k, total))
        kwargs: dict[str, Any] = {
            "query_embeddings": [[float(x) for x in embedding]],
            "n_results": n,
            "include": ["distances"],
        }
        if lecture_id:
            kwargs["where"] = {"lecture_id": lecture_id}
        try:
            res = self._collection.query(**kwargs)
        except Exception as exc:
            logger.warning("Chroma query failed: %s", exc)
            return []
        ids = (res.get("ids") or [[]])[0]
        dists = (res.get("distances") or [[]])[0]
        out: list[tuple[str, float]] = []
        for cid, dist in zip(ids, dists):
            sim = 1.0 - float(dist)
            out.append((cid, max(-1.0, min(1.0, sim))))
        return out

    def count(self) -> int:
        return int(self._collection.count())


class SQLiteVectorStore(VectorStore):
    """Fallback vector store used only if ChromaDB cannot be initialised."""

    name = "sqlite_fallback"

    def __init__(self, db: Database):
        self.db = db

    def upsert(self, items: Sequence[tuple[str, Sequence[float], dict[str, Any]]]) -> None:
        if not items:
            return
        with self.db.write() as conn:
            for cid, vec, _ in items:
                conn.execute(
                    "INSERT INTO chunk_vectors(chunk_id, embedding, dim) VALUES(?,?,?) "
                    "ON CONFLICT(chunk_id) DO UPDATE SET embedding=excluded.embedding, dim=excluded.dim",
                    (cid, vector_to_blob(vec), len(vec)),
                )

    def delete_lecture(self, lecture_id: str) -> None:
        self.db.execute(
            "DELETE FROM chunk_vectors WHERE chunk_id IN (SELECT id FROM chunks WHERE lecture_id = ?)",
            (lecture_id,),
        )

    def delete_ids(self, ids: Sequence[str]) -> None:
        ids = [i for i in ids if i]
        if not ids:
            return
        with self.db.write() as conn:
            conn.executemany("DELETE FROM chunk_vectors WHERE chunk_id = ?", [(i,) for i in ids])

    def query(
        self, embedding: Sequence[float], top_k: int = 20, lecture_id: str | None = None
    ) -> list[tuple[str, float]]:
        sql = (
            "SELECT v.chunk_id, v.embedding FROM chunk_vectors v "
            "JOIN chunks c ON c.id = v.chunk_id"
        )
        params: list[Any] = []
        if lecture_id:
            sql += " WHERE c.lecture_id = ?"
            params.append(lecture_id)
        rows = self.db.query(sql, params)
        scored = [(r["chunk_id"], cosine(embedding, blob_to_vector(r["embedding"]))) for r in rows]
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[:top_k]

    def count(self) -> int:
        return int(self.db.scalar("SELECT COUNT(*) FROM chunk_vectors") or 0)


def build_vector_store(path: Path, db: Database, backend: str = "auto") -> VectorStore:
    backend = (backend or "auto").lower()
    if backend == "sqlite":
        logger.info("Using SQLite vector store (explicitly configured)")
        return SQLiteVectorStore(db)
    try:
        store = ChromaVectorStore(path)
        logger.info("Using ChromaDB vector store at %s", path)
        return store
    except Exception as exc:
        if backend == "chroma":
            raise
        logger.warning("ChromaDB unavailable (%s), falling back to SQLite vectors", exc)
        return SQLiteVectorStore(db)
