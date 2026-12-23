from __future__ import annotations

import json
import logging
from typing import Any

from ..utils import iso, new_id
from .chunking import ChunkDraft, board_item_to_chunk, chunk_transcript

logger = logging.getLogger("blackbox.indexing")


def _add_chunks(rt, lecture_id: str, course: str, drafts: list[ChunkDraft]) -> list[str]:
    drafts = [d for d in drafts if (d.text or "").strip()]
    if not drafts:
        return []
    try:
        embeddings = rt.embeddings.embed_documents([d.text for d in drafts])
    except Exception as exc:
        logger.error("Embedding failed for %d chunks: %s", len(drafts), exc)
        embeddings = [None] * len(drafts)  # type: ignore[list-item]

    created_at = iso()
    ids: list[str] = []
    vector_items: list[tuple[str, list[float], dict[str, Any]]] = []
    with rt.db.write() as conn:
        for draft, emb in zip(drafts, embeddings):
            cid = new_id("ch")
            ids.append(cid)
            conn.execute(
                "INSERT INTO chunks(id, lecture_id, kind, text, start_ms, end_ms, source_id, topic, metadata_json, created_at) "
                "VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    cid, lecture_id, draft.kind, draft.text, int(draft.start_ms), int(draft.end_ms),
                    draft.source_id, draft.topic, json.dumps(draft.metadata or {}), created_at,
                ),
            )
            if rt.db.has_fts:
                conn.execute(
                    "INSERT INTO chunks_fts(chunk_id, lecture_id, kind, text) VALUES(?,?,?,?)",
                    (cid, lecture_id, draft.kind, draft.text),
                )
            if emb is not None:
                vector_items.append(
                    (
                        cid,
                        emb,
                        {
                            "lecture_id": lecture_id,
                            "kind": draft.kind,
                            "course": course,
                            "start_ms": int(draft.start_ms),
                        },
                    )
                )
    if vector_items:
        try:
            rt.vectors.upsert(vector_items)
        except Exception as exc:
            logger.error("Vector upsert failed: %s", exc)
    return ids


def rebuild_transcript_chunks(rt, lecture_id: str) -> int:
    """Rebuild transcript chunks from all stored segments, preserving timestamps."""
    lecture = rt.db.query_one("SELECT id, course FROM lectures WHERE id = ?", (lecture_id,))
    if not lecture:
        return 0
    old_ids = [
        r["id"]
        for r in rt.db.query(
            "SELECT id FROM chunks WHERE lecture_id = ? AND kind = 'transcript'", (lecture_id,)
        )
    ]
    if old_ids:
        rt.vectors.delete_ids(old_ids)
        with rt.db.write() as conn:
            if rt.db.has_fts:
                conn.executemany("DELETE FROM chunks_fts WHERE chunk_id = ?", [(i,) for i in old_ids])
            conn.execute("DELETE FROM chunks WHERE lecture_id = ? AND kind = 'transcript'", (lecture_id,))
    segments = rt.db.query(
        "SELECT id, capture_id, start_ms, end_ms, text FROM transcript_segments WHERE lecture_id = ? ORDER BY start_ms, seq",
        (lecture_id,),
    )
    drafts = chunk_transcript(segments, max_chars=440, overlap_segments=1)
    _add_chunks(rt, lecture_id, lecture["course"], drafts)
    return len(drafts)


def index_board_item(rt, lecture_id: str, item: dict[str, Any], course: str) -> str | None:
    draft = board_item_to_chunk(item)
    if draft is None:
        return None
    ids = _add_chunks(rt, lecture_id, course, [draft])
    return ids[0] if ids else None


def delete_lecture_chunks(rt, lecture_id: str) -> None:
    rt.vectors.delete_lecture(lecture_id)
    with rt.db.write() as conn:
        if rt.db.has_fts:
            conn.execute("DELETE FROM chunks_fts WHERE lecture_id = ?", (lecture_id,))
        conn.execute("DELETE FROM chunks WHERE lecture_id = ?", (lecture_id,))
