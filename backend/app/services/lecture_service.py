from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from ..utils import duration_label, fmt_timestamp, iso, parse_dt, relative_time_label, utcnow

ONLINE_WINDOW_SECONDS = 45


def is_device_online(device: dict[str, Any] | None, now=None) -> bool:
    if not device or device.get("revoked") or not device.get("last_seen_at"):
        return False
    try:
        delta = (now or utcnow()) - parse_dt(device["last_seen_at"])
        return delta.total_seconds() <= ONLINE_WINDOW_SECONDS
    except Exception:
        return False


def device_out(device: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": device["id"],
        "name": device["name"],
        "key_prefix": device.get("key_prefix"),
        "online": is_device_online(device),
        "last_seen_at": device.get("last_seen_at"),
        "created_at": device["created_at"],
        "revoked": bool(device.get("revoked")),
    }


def transcript_out(seg: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": seg["id"],
        "lecture_id": seg["lecture_id"],
        "start_ms": int(seg["start_ms"]),
        "end_ms": int(seg["end_ms"]),
        "timestamp": fmt_timestamp(seg["start_ms"]),
        "text": seg["text"],
    }


def board_out(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": item["id"],
        "lecture_id": item["lecture_id"],
        "capture_id": item.get("capture_id"),
        "offset_ms": int(item.get("offset_ms") or 0),
        "timestamp": fmt_timestamp(item.get("offset_ms") or 0),
        "kind": item["kind"],
        "title": item.get("title") or "",
        "latex": item.get("latex"),
        "description": item.get("description") or "",
        "image_url": f"/api/lectures/{item['lecture_id']}/board/{item['id']}/image" if item.get("image_path") else None,
        "source_text": item.get("source_text"),
        "seq": int(item.get("seq") or 0),
    }


def summary_out(row: dict[str, Any] | None) -> dict[str, Any] | None:
    if not row:
        return None

    def _loads(key: str) -> list:
        try:
            v = json.loads(row.get(key) or "[]")
            return v if isinstance(v, list) else []
        except Exception:
            return []

    return {
        "lecture_id": row["lecture_id"],
        "overview": row["overview"],
        "takeaways": _loads("takeaways_json"),
        "key_terms": _loads("key_terms_json"),
        "formula_sheet": _loads("formula_sheet_json"),
        "model": row.get("model"),
        "generated_at": row["generated_at"],
    }


def lecture_out(rt, row: dict[str, Any]) -> dict[str, Any]:
    lid = row["id"]
    db = rt.db
    formula_count = int(db.scalar("SELECT COUNT(*) FROM board_items WHERE lecture_id = ? AND kind = 'formula'", (lid,)) or 0)
    question_count = int(db.scalar("SELECT COUNT(*) FROM questions WHERE lecture_id = ?", (lid,)) or 0)
    device = None
    if row.get("device_id"):
        d = db.query_one("SELECT * FROM devices WHERE id = ?", (row["device_id"],))
        if d:
            device = {
                "id": d["id"],
                "name": d["name"],
                "online": is_device_online(d),
                "last_seen_at": d.get("last_seen_at"),
            }
    latest = db.query_one(
        "SELECT id, captured_at FROM captures WHERE lecture_id = ? AND kind = 'image' ORDER BY captured_at DESC, created_at DESC LIMIT 1",
        (lid,),
    )
    share_token = row.get("share_token")
    return {
        "id": lid,
        "title": row["title"],
        "course": row["course"],
        "started_at": row["started_at"],
        "ended_at": row.get("ended_at"),
        "duration_seconds": int(row.get("duration_seconds") or 0),
        "duration_label": duration_label(row.get("duration_seconds")),
        "date_label": relative_time_label(row["started_at"]),
        "status": row["status"],
        "created_by": row.get("created_by"),
        "device_id": row.get("device_id"),
        "device": device,
        "is_demo": bool(row.get("is_demo")),
        "audio_available": bool(row.get("audio_available")),
        "summary_status": row.get("summary_status") or "none",
        "summary_error": row.get("summary_error"),
        "formula_count": formula_count,
        "question_count": question_count,
        "share_token": share_token,
        "share_path": f"/share/{share_token}" if share_token else None,
        "latest_board_url": f"/api/captures/{latest['id']}/file" if latest else None,
        "latest_board_at": latest["captured_at"] if latest else None,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def lecture_detail(rt, lecture_id: str) -> dict[str, Any] | None:
    row = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if not row:
        return None
    out = lecture_out(rt, row)
    segs = rt.db.query(
        "SELECT * FROM transcript_segments WHERE lecture_id = ? ORDER BY start_ms, seq", (lecture_id,)
    )
    items = rt.db.query(
        "SELECT * FROM board_items WHERE lecture_id = ? ORDER BY offset_ms, seq", (lecture_id,)
    )
    summary = rt.db.query_one("SELECT * FROM summaries WHERE lecture_id = ?", (lecture_id,))
    counts = rt.db.query_one(
        "SELECT COUNT(*) AS total, SUM(CASE WHEN status IN ('queued','processing') THEN 1 ELSE 0 END) AS pending "
        "FROM captures WHERE lecture_id = ?",
        (lecture_id,),
    )
    # Re-read the lecture row after its children so summary/status fields reflect the same
    # moment as the transcript, board and summary payloads (a worker may commit between reads).
    fresh = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if fresh:
        out = lecture_out(rt, fresh)
    out.update(
        {
            "transcript": [transcript_out(s) for s in segs],
            "board_items": [board_out(b) for b in items],
            "summary": summary_out(summary),
            "captures_count": int((counts or {}).get("total") or 0),
            "pending_captures": int((counts or {}).get("pending") or 0),
        }
    )
    return out


def mark_lecture_finished(rt, lecture_id: str) -> dict[str, Any] | None:
    row = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if not row:
        return None
    now = utcnow()
    started = parse_dt(row["started_at"])
    last_capture = rt.db.query_one(
        "SELECT MAX(offset_ms) AS max_offset FROM captures WHERE lecture_id = ?", (lecture_id,)
    )
    offset_s = int(((last_capture or {}).get("max_offset") or 0) / 1000.0)
    desired_duration = max(int(row.get("duration_seconds") or 0), offset_s)
    # Always keep at least one minute for a finished live lecture.
    desired_duration = max(desired_duration, 60 if row.get("status") == "live" else desired_duration)
    ended = max(now, started + timedelta(seconds=desired_duration))
    current_summary = row.get("summary_status") or "none"
    next_summary = "pending" if current_summary in ("none", "failed", "pending") else current_summary
    rt.db.execute(
        "UPDATE lectures SET status = 'completed', ended_at = ?, duration_seconds = ?, summary_status = ?, updated_at = ? WHERE id = ?",
        (iso(ended), desired_duration, next_summary, iso(now), lecture_id),
    )
    return rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
