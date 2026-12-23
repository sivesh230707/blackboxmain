from __future__ import annotations

import json
import logging
import mimetypes
from pathlib import Path
from typing import Any

from ..utils import content_hash, iso, new_id, normalize_ws, parse_dt
from .indexing import index_board_item, rebuild_transcript_chunks
from .vision import extract_board

logger = logging.getLogger("blackbox.ingestion")


def register_capture(
    rt,
    *,
    lecture_id: str,
    device_id: str | None,
    kind: str,
    file_path: str | Path,
    original_name: str | None,
    captured_at: str,
    client_capture_id: str | None = None,
) -> dict[str, Any]:
    """Persist a queued capture record and return it. Dedupe is handled by the caller/DB index."""
    lecture = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if not lecture:
        raise ValueError("Lecture not found")
    offset_ms = max(0, int((parse_dt(captured_at) - parse_dt(lecture["started_at"])).total_seconds() * 1000))
    cap_id = new_id("cap")
    now = iso()
    with rt.db.write() as conn:
        conn.execute(
            "INSERT INTO captures(id, lecture_id, device_id, kind, captured_at, offset_ms, file_path, original_name, "
            "client_capture_id, status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                cap_id, lecture_id, device_id, kind, captured_at, offset_ms, str(file_path),
                original_name, client_capture_id, "queued", now, now,
            ),
        )
        if device_id:
            conn.execute("UPDATE devices SET last_seen_at = ? WHERE id = ?", (now, device_id))
        conn.execute("UPDATE lectures SET updated_at = ? WHERE id = ?", (now, lecture_id))
    return rt.db.query_one("SELECT * FROM captures WHERE id = ?", (cap_id,))  # type: ignore[return-value]


def process_audio_capture(rt, capture_id: str) -> dict[str, Any]:
    """Transcribe one uploaded audio chunk and rebuild timestamped transcript chunks."""
    cap = rt.db.query_one("SELECT * FROM captures WHERE id = ?", (capture_id,))
    if not cap:
        raise ValueError(f"Capture {capture_id} not found")
    lecture = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (cap["lecture_id"],))
    if not lecture:
        raise ValueError("Lecture not found")
    now = iso()
    rt.db.execute(
        "UPDATE captures SET status = 'processing', error = NULL, updated_at = ? WHERE id = ?", (now, capture_id)
    )
    try:
        path = Path(cap["file_path"])
        if not path.exists():
            raise FileNotFoundError(f"Audio file missing: {path.name}")
        hint = cap.get("original_name") or path.name
        local_segments = rt.stt.transcribe(path, hint=hint)
        offset_ms = int(cap.get("offset_ms") or 0)
        existing_max = rt.db.scalar(
            "SELECT COALESCE(MAX(seq), -1) FROM transcript_segments WHERE lecture_id = ?", (cap["lecture_id"],)
        )
        seq = int(existing_max or -1) + 1
        added: list[dict[str, Any]] = []
        created = iso()
        with rt.db.write() as conn:
            conn.execute("DELETE FROM transcript_segments WHERE capture_id = ?", (capture_id,))
            for seg in local_segments:
                text = normalize_ws(str(seg.get("text") or ""))
                if not text:
                    continue
                sid = new_id("seg")
                start_ms = offset_ms + max(0, int(seg["start_ms"]))
                end_ms = offset_ms + max(int(seg["end_ms"]), int(seg["start_ms"]) + 400)
                conn.execute(
                    "INSERT INTO transcript_segments(id, lecture_id, capture_id, seq, start_ms, end_ms, text, created_at) "
                    "VALUES(?,?,?,?,?,?,?,?)",
                    (sid, cap["lecture_id"], capture_id, seq, start_ms, end_ms, text, created),
                )
                added.append({"id": sid, "lecture_id": cap["lecture_id"], "start_ms": start_ms, "end_ms": end_ms, "text": text})
                seq += 1
            ended_ms = offset_ms + max((s["end_ms"] - offset_ms for s in local_segments), default=0)
            duration = max(int(lecture.get("duration_seconds") or 0), int(round(ended_ms / 1000.0)))
            conn.execute(
                "UPDATE lectures SET duration_seconds = ?, audio_available = 1, updated_at = ? WHERE id = ?",
                (duration, iso(), cap["lecture_id"]),
            )
            conn.execute(
                "UPDATE captures SET status = 'done', error = NULL, updated_at = ? WHERE id = ?", (iso(), capture_id)
            )
        chunk_count = rebuild_transcript_chunks(rt, cap["lecture_id"])
        logger.info("Audio capture %s processed: %d segments, %d transcript chunks", capture_id, len(added), chunk_count)
        return {
            "lecture_id": cap["lecture_id"],
            "capture_id": capture_id,
            "segments": added,
            "chunk_count": chunk_count,
            "stt_backend": rt.stt.backend,
        }
    except Exception as exc:
        rt.db.execute(
            "UPDATE captures SET status = 'failed', error = ?, updated_at = ? WHERE id = ?",
            (str(exc)[:800], iso(), capture_id),
        )
        raise


def _sniff_mime(path: Path, original_name: str | None) -> str:
    name = original_name or path.name
    mime = mimetypes.guess_type(name)[0]
    if mime in ("image/jpeg", "image/png", "image/webp"):
        return mime
    try:
        head = path.read_bytes()[:12]
    except Exception:
        head = b""
    if head.startswith(b"\x89PNG"):
        return "image/png"
    if head.startswith(b"\xff\xd8"):
        return "image/jpeg"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    return "image/jpeg"


def process_image_capture(rt, capture_id: str) -> dict[str, Any]:
    """Run vision extraction on a board photo, persist + index new blocks."""
    cap = rt.db.query_one("SELECT * FROM captures WHERE id = ?", (capture_id,))
    if not cap:
        raise ValueError(f"Capture {capture_id} not found")
    lecture = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (cap["lecture_id"],))
    if not lecture:
        raise ValueError("Lecture not found")
    rt.db.execute(
        "UPDATE captures SET status = 'processing', error = NULL, updated_at = ? WHERE id = ?", (iso(), capture_id)
    )
    try:
        path = Path(cap["file_path"])
        if not path.exists():
            raise FileNotFoundError(f"Image file missing: {path.name}")
        image_bytes = path.read_bytes()
        mime = _sniff_mime(path, cap.get("original_name"))
        hint = cap.get("original_name") or path.name
        extraction = extract_board(rt, image_bytes, mime, hint)
        offset_ms = int(cap.get("offset_ms") or 0)
        inserted: list[dict[str, Any]] = []
        skipped = 0
        now = iso()
        seq = int(rt.db.scalar("SELECT COALESCE(MAX(seq), -1) FROM board_items WHERE lecture_id = ?", (cap["lecture_id"],)) or -1) + 1
        for block in extraction.blocks:
            kind = block.kind
            title = normalize_ws(block.title or "")
            latex = block.latex or None
            description = normalize_ws(block.description or "")
            source_text = normalize_ws(block.source_text or "")
            if kind == "formula" and not latex:
                kind = "text"
            if kind == "diagram" and not description:
                description = source_text or title or "Board diagram"
            if not (title or latex or description or source_text):
                continue
            chash = content_hash(kind, title, latex or "", description, source_text)
            item_id = new_id("bd")
            item = {
                "id": item_id,
                "lecture_id": cap["lecture_id"],
                "capture_id": capture_id,
                "offset_ms": offset_ms,
                "kind": kind,
                "title": title or ("Formula" if kind == "formula" else "Board note"),
                "latex": latex,
                "description": description,
                "image_path": str(path),
                "source_text": source_text or None,
                "seq": seq,
                "content_hash": chash,
                "created_at": now,
            }
            with rt.db.write() as conn:
                cur = conn.execute(
                    "INSERT OR IGNORE INTO board_items(id, lecture_id, capture_id, offset_ms, kind, title, latex, description, "
                    "image_path, source_text, seq, content_hash, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        item["id"], item["lecture_id"], item["capture_id"], offset_ms, kind, item["title"], latex,
                        description, item["image_path"], item["source_text"], seq, chash, now,
                    ),
                )
                if cur.rowcount == 0:
                    skipped += 1
                    continue
            seq += 1
            index_board_item(rt, cap["lecture_id"], item, lecture["course"])
            inserted.append(item)
        status = "unchanged" if (extraction.blocks and not inserted and skipped) else "done"
        rt.db.execute("UPDATE captures SET status = ?, error = NULL, updated_at = ? WHERE id = ?", (status, iso(), capture_id))
        rt.db.execute("UPDATE lectures SET updated_at = ? WHERE id = ?", (iso(), cap["lecture_id"]))
        logger.info("Image capture %s processed: %d blocks, %d new", capture_id, len(extraction.blocks), len(inserted))
        return {
            "lecture_id": cap["lecture_id"],
            "capture_id": capture_id,
            "items": [public_board_item(i) for i in inserted],
            "unchanged": status == "unchanged",
        }
    except Exception as exc:
        rt.db.execute(
            "UPDATE captures SET status = 'failed', error = ?, updated_at = ? WHERE id = ?",
            (str(exc)[:800], iso(), capture_id),
        )
        raise


def public_board_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item["id"],
        "lecture_id": item["lecture_id"],
        "capture_id": item.get("capture_id"),
        "offset_ms": int(item.get("offset_ms") or 0),
        "kind": item["kind"],
        "title": item.get("title") or "",
        "latex": item.get("latex"),
        "description": item.get("description") or "",
        "source_text": item.get("source_text"),
        "seq": int(item.get("seq") or 0),
        "image_url": f"/api/lectures/{item['lecture_id']}/board/{item['id']}/image" if item.get("image_path") else None,
    }
