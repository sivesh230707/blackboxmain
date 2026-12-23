from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile, status

from ..deps import get_device, get_rt, require_teacher, touch_device
from ..models.schemas import IngestAck
from ..services.ingestion import register_capture
from ..services.jobs import enqueue_job
from ..utils import iso, new_id, parse_dt

router = APIRouter(tags=["device-ingest"])

AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".mp4", ".webm", ".ogg", ".flac"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def safe_name(name: str, fallback: str) -> str:
    base = (name or fallback).replace("\\", "/").split("/")[-1]
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._")
    if not cleaned:
        cleaned = fallback
    return cleaned[:120]


def _validate_captured_at(value: str):
    try:
        return iso(parse_dt(value))
    except Exception:
        raise HTTPException(status_code=422, detail="captured_at must be an ISO-8601 timestamp or epoch seconds.")


def _check_lecture(rt, lecture_id: str) -> dict:
    lecture = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    if lecture["status"] == "completed":
        raise HTTPException(status_code=409, detail="This lecture has finished and is no longer accepting captures.")
    return lecture


@router.post("/ingest/audio", response_model=IngestAck, status_code=status.HTTP_202_ACCEPTED)
async def ingest_audio(
    request: Request,
    lecture_id: str = Form(...),
    captured_at: str = Form(...),
    file: UploadFile = File(...),
    client_capture_id: str | None = Form(default=None),
    device=Depends(get_device),
):
    rt = get_rt(request)
    _check_lecture(rt, lecture_id)
    captured_iso = _validate_captured_at(captured_at)
    original = safe_name(file.filename or "chunk.wav", "chunk.wav")
    ext = Path(original).suffix.lower()
    if ext not in AUDIO_EXTENSIONS:
        raise HTTPException(status_code=415, detail=f"Unsupported audio type '{ext or 'unknown'}'. Use WAV, MP3, M4A, OGG, FLAC or WEBM.")
    if client_capture_id:
        existing = rt.db.query_one(
            "SELECT * FROM captures WHERE device_id = ? AND client_capture_id = ?", (device["id"], client_capture_id)
        )
        if existing:
            return {"capture_id": existing["id"], "lecture_id": existing["lecture_id"], "kind": "audio", "status": existing["status"], "deduplicated": True}
    data = await file.read(rt.settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > rt.settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {rt.settings.max_upload_mb} MB.")
    if not data:
        raise HTTPException(status_code=400, detail="The audio file is empty.")
    folder = rt.settings.uploads_dir / lecture_id / "audio"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{new_id('cap')}_{original}"
    dest.write_bytes(data)
    try:
        cap = register_capture(
            rt, lecture_id=lecture_id, device_id=device["id"], kind="audio", file_path=dest,
            original_name=original, captured_at=captured_iso, client_capture_id=client_capture_id,
        )
    except sqlite3.IntegrityError:
        dest.unlink(missing_ok=True)
        existing = rt.db.query_one(
            "SELECT * FROM captures WHERE device_id = ? AND client_capture_id = ?", (device["id"], client_capture_id)
        )
        if existing:
            return {"capture_id": existing["id"], "lecture_id": existing["lecture_id"], "kind": "audio", "status": existing["status"], "deduplicated": True}
        raise
    touch_device(rt, device["id"])
    enqueue_job(rt, lecture_id, "process_audio", {"capture_id": cap["id"]})
    await rt.events.broadcast(
        {"type": "capture_received", "lecture_id": lecture_id, "capture_id": cap["id"], "kind": "audio", "device_id": device["id"]}
    )
    return {"capture_id": cap["id"], "lecture_id": lecture_id, "kind": "audio", "status": "queued", "deduplicated": False}


def _looks_like_image(data: bytes) -> bool:
    return (
        data.startswith(b"\xff\xd8\xff")
        or data.startswith(b"\x89PNG\r\n\x1a\n")
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")
    )


@router.post("/ingest/image", response_model=IngestAck, status_code=status.HTTP_202_ACCEPTED)
async def ingest_image(
    request: Request,
    lecture_id: str = Form(...),
    captured_at: str = Form(...),
    file: UploadFile = File(...),
    client_capture_id: str | None = Form(default=None),
    device=Depends(get_device),
):
    rt = get_rt(request)
    _check_lecture(rt, lecture_id)
    captured_iso = _validate_captured_at(captured_at)
    original = safe_name(file.filename or "board.jpg", "board.jpg")
    ext = Path(original).suffix.lower()
    if ext not in IMAGE_EXTENSIONS:
        raise HTTPException(status_code=415, detail=f"Unsupported image type '{ext or 'unknown'}'. Use JPG, PNG or WEBP.")
    if client_capture_id:
        existing = rt.db.query_one(
            "SELECT * FROM captures WHERE device_id = ? AND client_capture_id = ?", (device["id"], client_capture_id)
        )
        if existing:
            return {"capture_id": existing["id"], "lecture_id": existing["lecture_id"], "kind": "image", "status": existing["status"], "deduplicated": True}
    data = await file.read(rt.settings.max_upload_mb * 1024 * 1024 + 1)
    if len(data) > rt.settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(status_code=413, detail=f"File is larger than {rt.settings.max_upload_mb} MB.")
    if not data or not _looks_like_image(data):
        raise HTTPException(status_code=415, detail="The uploaded file is not a valid JPEG, PNG or WEBP image.")
    folder = rt.settings.uploads_dir / lecture_id / "images"
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{new_id('cap')}_{original}"
    dest.write_bytes(data)
    try:
        cap = register_capture(
            rt, lecture_id=lecture_id, device_id=device["id"], kind="image", file_path=dest,
            original_name=original, captured_at=captured_iso, client_capture_id=client_capture_id,
        )
    except sqlite3.IntegrityError:
        dest.unlink(missing_ok=True)
        existing = rt.db.query_one(
            "SELECT * FROM captures WHERE device_id = ? AND client_capture_id = ?", (device["id"], client_capture_id)
        )
        if existing:
            return {"capture_id": existing["id"], "lecture_id": existing["lecture_id"], "kind": "image", "status": existing["status"], "deduplicated": True}
        raise
    touch_device(rt, device["id"])
    enqueue_job(rt, lecture_id, "process_image", {"capture_id": cap["id"]})
    await rt.events.broadcast(
        {"type": "capture_received", "lecture_id": lecture_id, "capture_id": cap["id"], "kind": "image", "device_id": device["id"]}
    )
    return {"capture_id": cap["id"], "lecture_id": lecture_id, "kind": "image", "status": "queued", "deduplicated": False}


@router.post("/device/heartbeat")
async def heartbeat(request: Request, device=Depends(get_device)):
    rt = get_rt(request)
    touch_device(rt, device["id"])
    await rt.events.broadcast({"type": "device", "device_id": device["id"], "lecture_id": None})
    return {"ok": True, "device_id": device["id"], "server_time": iso()}


@router.post("/lectures/{lecture_id}/import-photos", response_model=dict, status_code=202)
async def import_photos(
    lecture_id: str,
    request: Request,
    user=Depends(require_teacher),
):
    """Import every classroom photo from the configured photos dir into a lecture as board captures.

    Scans BLACKBOX_PHOTOS_DIR (default C:\\Users\\sives\\photos) for JPG/PNG/WEBP files and
    ingests each one through the same image pipeline as /ingest/image (vision extraction +
    indexing). Skips files already imported (by filename dedup).
    """
    rt = get_rt(request)
    _check_lecture(rt, lecture_id)

    # Use a "Local Photos Import" device for captures from the local photos folder.
    device_row = rt.db.query_one(
        "SELECT * FROM devices WHERE name = ? AND revoked = 0", ("Local Photos Import",)
    )
    if not device_row:
        from ..utils import sha256_text
        import secrets
        key = "bbx_" + secrets.token_urlsafe(24)
        did = new_id("dev")
        now = iso()
        rt.db.execute(
            "INSERT INTO devices(id, name, key_hash, key_prefix, last_seen_at, created_at, revoked) "
            "VALUES(?,?,?,?,?,?,0)",
            (did, "Local Photos Import", sha256_text(key), "local-import", None, now),
        )
        device_row = rt.db.query_one("SELECT * FROM devices WHERE id = ?", (did,))

    photos_dir = Path(rt.settings.photos_dir_path)
    if not photos_dir.exists():
        raise HTTPException(status_code=404, detail=f"Photos directory not found: {photos_dir}")

    image_files = sorted(
        p for p in photos_dir.iterdir()
        if p.is_file() and p.suffix.lower() in IMAGE_EXTENSIONS
    )

    imported = 0
    skipped = 0
    errors: list[str] = []

    for img_path in image_files:
        client_capture_id = f"photos-{img_path.stem}"
        # Dedup by client_capture_id
        existing = rt.db.query_one(
            "SELECT * FROM captures WHERE device_id = ? AND client_capture_id = ?",
            (device_row["id"], client_capture_id),
        )
        if existing:
            skipped += 1
            continue

        try:
            data = img_path.read_bytes()
            if not data or not _looks_like_image(data):
                errors.append(f"{img_path.name}: not a valid image")
                continue

            folder = rt.settings.uploads_dir / lecture_id / "images"
            folder.mkdir(parents=True, exist_ok=True)
            dest = folder / f"{new_id('cap')}_{safe_name(img_path.name, 'board.jpg')}"
            dest.write_bytes(data)

            cap = register_capture(
                rt,
                lecture_id=lecture_id,
                device_id=device_row["id"],
                kind="image",
                file_path=dest,
                original_name=img_path.name,
                captured_at=iso(),
                client_capture_id=client_capture_id,
            )
            touch_device(rt, device_row["id"])
            enqueue_job(rt, lecture_id, "process_image", {"capture_id": cap["id"]})
            imported += 1

        except Exception as exc:  # noqa: BLE001
            errors.append(f"{img_path.name}: {exc}")

    await rt.events.broadcast(
        {"type": "capture_received", "lecture_id": lecture_id, "kind": "image", "device_id": device_row["id"], "batch": True}
    )

    return {
        "lecture_id": lecture_id,
        "photos_dir": str(photos_dir),
        "found": len(image_files),
        "imported": imported,
        "skipped": skipped,
        "errors": errors,
    }

