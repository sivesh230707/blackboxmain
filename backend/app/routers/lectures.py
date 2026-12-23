from __future__ import annotations

import io
import logging
import mimetypes
import shutil
import wave
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse

from ..deps import get_current_user, get_current_user_flexible, get_rt, require_teacher
from ..models.schemas import (
    BoardItemOut,
    LectureCreateIn,
    LectureDetailOut,
    LectureOut,
    LectureUpdateIn,
    MessageOut,
    SummaryOut,
    TranscriptSegmentOut,
)
from ..services.jobs import enqueue_job
from ..services.lecture_service import (
    board_out,
    lecture_detail,
    lecture_out,
    mark_lecture_finished,
    summary_out,
    transcript_out,
)
from ..services.sharing import delete_lecture_index
from ..utils import iso, new_id, new_token

logger = logging.getLogger("blackbox.lectures")
router = APIRouter(prefix="/api/lectures", tags=["lectures"])
capture_router = APIRouter(prefix="/api/captures", tags=["captures"])


def _require_lecture(rt, lecture_id: str) -> dict:
    row = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    return row


@router.get("", response_model=list[LectureOut])
def list_lectures(
    request: Request,
    course: str | None = Query(default=None),
    q: str | None = Query(default=None),
    user=Depends(get_current_user),
):
    rt = get_rt(request)
    sql = "SELECT * FROM lectures"
    clauses: list[str] = []
    params: list = []
    if course:
        clauses.append("course = ?")
        params.append(course)
    if q:
        clauses.append("(lower(title) LIKE ? OR lower(course) LIKE ?)")
        like = f"%{q.strip().lower()}%"
        params.extend([like, like])
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY started_at DESC, created_at DESC"
    rows = rt.db.query(sql, params)
    return [lecture_out(rt, r) for r in rows]


@router.post("", response_model=LectureDetailOut, status_code=201)
def create_lecture(body: LectureCreateIn, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    if body.device_id:
        d = rt.db.query_one("SELECT id FROM devices WHERE id = ? AND revoked = 0", (body.device_id,))
        if not d:
            raise HTTPException(status_code=404, detail="Selected device was not found.")
    lid = new_id("lec")
    now = iso()
    rt.db.execute(
        "INSERT INTO lectures(id, title, course, started_at, status, created_by, device_id, summary_status, created_at, updated_at) "
        "VALUES(?,?,?,?, 'live', ?, ?, 'none', ?, ?)",
        (lid, body.title.strip(), body.course.strip(), now, user["id"], body.device_id, now, now),
    )
    return lecture_detail(rt, lid)


@router.get("/{lecture_id}", response_model=LectureDetailOut)
def get_lecture(lecture_id: str, request: Request, user=Depends(get_current_user)):
    rt = get_rt(request)
    detail = lecture_detail(rt, lecture_id)
    if not detail:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    return detail


@router.patch("/{lecture_id}", response_model=LectureOut)
def update_lecture(lecture_id: str, body: LectureUpdateIn, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    row = _require_lecture(rt, lecture_id)
    title = body.title.strip() if body.title is not None else row["title"]
    course = body.course.strip() if body.course is not None else row["course"]
    rt.db.execute(
        "UPDATE lectures SET title = ?, course = ?, updated_at = ? WHERE id = ?",
        (title, course, iso(), lecture_id),
    )
    return lecture_out(rt, _require_lecture(rt, lecture_id))


@router.delete("/{lecture_id}", response_model=MessageOut)
def delete_lecture(lecture_id: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    _require_lecture(rt, lecture_id)
    delete_lecture_index(rt, lecture_id)
    rt.db.execute("DELETE FROM lectures WHERE id = ?", (lecture_id,))
    folder = rt.settings.uploads_dir / lecture_id
    try:
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)
    except Exception as exc:
        logger.warning("Could not remove upload folder for %s: %s", lecture_id, exc)
    return {"message": "Lecture deleted."}


@router.post("/{lecture_id}/finish", response_model=LectureDetailOut)
async def finish_lecture(lecture_id: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    _require_lecture(rt, lecture_id)
    mark_lecture_finished(rt, lecture_id)
    job_id = enqueue_job(rt, lecture_id, "generate_summary", {})
    await rt.events.broadcast(
        {"type": "lecture", "lecture_id": lecture_id, "status": "completed", "summary_status": "pending", "job_id": job_id}
    )
    return lecture_detail(rt, lecture_id)


@router.post("/{lecture_id}/summary", response_model=LectureDetailOut)
async def regenerate_summary(lecture_id: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    _require_lecture(rt, lecture_id)
    rt.db.execute(
        "UPDATE lectures SET summary_status = 'pending', summary_error = NULL, updated_at = ? WHERE id = ?",
        (iso(), lecture_id),
    )
    job_id = enqueue_job(rt, lecture_id, "generate_summary", {})
    await rt.events.broadcast(
        {"type": "lecture", "lecture_id": lecture_id, "summary_status": "pending", "job_id": job_id}
    )
    return lecture_detail(rt, lecture_id)


@router.get("/{lecture_id}/transcript", response_model=list[TranscriptSegmentOut])
def get_transcript(lecture_id: str, request: Request, user=Depends(get_current_user)):
    rt = get_rt(request)
    _require_lecture(rt, lecture_id)
    rows = rt.db.query(
        "SELECT * FROM transcript_segments WHERE lecture_id = ? ORDER BY start_ms, seq", (lecture_id,)
    )
    return [transcript_out(r) for r in rows]


@router.get("/{lecture_id}/board", response_model=list[BoardItemOut])
def get_board(lecture_id: str, request: Request, user=Depends(get_current_user)):
    rt = get_rt(request)
    _require_lecture(rt, lecture_id)
    rows = rt.db.query("SELECT * FROM board_items WHERE lecture_id = ? ORDER BY offset_ms, seq", (lecture_id,))
    return [board_out(r) for r in rows]


@router.get("/{lecture_id}/summary", response_model=SummaryOut)
def get_summary(lecture_id: str, request: Request, user=Depends(get_current_user)):
    rt = get_rt(request)
    _require_lecture(rt, lecture_id)
    row = rt.db.query_one("SELECT * FROM summaries WHERE lecture_id = ?", (lecture_id,))
    if not row:
        raise HTTPException(status_code=404, detail="This lecture has no summary yet.")
    return summary_out(row)


@router.get("/{lecture_id}/audio")
def get_lecture_audio(
    lecture_id: str,
    request: Request,
    user=Depends(get_current_user_flexible),
):
    """Return a single WAV timeline for the lecture, placing each audio chunk at its offset.

    Gaps are filled with silence so the timestamp shown in the notes is the real
    playback position. If there is no captured audio (for example the fixture lecture),
    a 404 tells the UI to keep seek-as-highlight mode.
    """
    rt = get_rt(request)
    _require_lecture(rt, lecture_id)
    caps = rt.db.query(
        "SELECT file_path, offset_ms FROM captures WHERE lecture_id = ? AND kind = 'audio' "
        "AND status IN ('done','unchanged') ORDER BY offset_ms, captured_at",
        (lecture_id,),
    )
    if not caps:
        raise HTTPException(status_code=404, detail="No audio was captured for this lecture.")
    params = None
    cursor = 0
    frames_out = bytearray()
    used = 0
    uploads_root = rt.settings.uploads_dir.resolve()
    for cap in caps:
        path = Path(cap["file_path"])
        if not path.exists():
            continue
        try:
            # Only audio that was actually uploaded for this lecture is part of its timeline.
            # Seeded fixture rows reference bundled sample assets for provenance only.
            if not path.resolve().is_relative_to(uploads_root):
                continue
        except Exception:
            continue
        try:
            with wave.open(str(path), "rb") as w:
                p = (w.getnchannels(), w.getsampwidth(), w.getframerate())
                if params is None:
                    if p[1] != 2:
                        continue
                    params = p
                elif p != params:
                    continue
                n = w.getnframes()
                data = w.readframes(n)
                if not data:
                    continue
                target = int(round((int(cap.get("offset_ms") or 0) / 1000.0) * params[2]))
                if target < cursor:
                    # Overlapping chunk: skip rather than corrupt the timeline.
                    continue
                gap = target - cursor
                if gap > 0:
                    frames_out.extend(b"\x00" * (gap * params[0] * params[1]))
                    cursor += gap
                frames_out.extend(data)
                cursor += n
                used += 1
        except Exception as exc:
            logger.debug("Skipping unreadable audio capture %s: %s", cap["file_path"], exc)
    if params is None or used == 0:
        raise HTTPException(status_code=404, detail="Captured audio is not available as playable WAV.")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as out:
        out.setnchannels(params[0])
        out.setsampwidth(params[1])
        out.setframerate(params[2])
        out.writeframes(bytes(frames_out))
    return Response(content=buf.getvalue(), media_type="audio/wav", headers={"Cache-Control": "no-store"})


@router.get("/{lecture_id}/board/{item_id}/image")
def get_board_image(
    lecture_id: str,
    item_id: str,
    request: Request,
    user=Depends(get_current_user_flexible),
):
    rt = get_rt(request)
    item = rt.db.query_one(
        "SELECT image_path FROM board_items WHERE id = ? AND lecture_id = ?", (item_id, lecture_id)
    )
    if not item or not item.get("image_path") or not Path(item["image_path"]).exists():
        raise HTTPException(status_code=404, detail="Board image not found.")
    path = Path(item["image_path"])
    media = mimetypes.guess_type(path.name)[0] or "image/png"
    return FileResponse(path, media_type=media, headers={"Cache-Control": "private, max-age=300"})


@capture_router.get("/{capture_id}/file")
def get_capture_file(
    capture_id: str,
    request: Request,
    user=Depends(get_current_user_flexible),
):
    """Serve the raw uploaded file for a capture (used for live board thumbnails)."""
    rt = get_rt(request)
    cap = rt.db.query_one("SELECT file_path, kind FROM captures WHERE id = ?", (capture_id,))
    if not cap or not cap.get("file_path") or not Path(cap["file_path"]).exists():
        raise HTTPException(status_code=404, detail="Capture file not found.")
    path = Path(cap["file_path"])
    media = mimetypes.guess_type(path.name)[0] or ("image/png" if cap["kind"] == "image" else "audio/wav")
    return FileResponse(path, media_type=media, headers={"Cache-Control": "private, max-age=300"})
