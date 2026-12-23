from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, Request

from ..deps import get_rt, require_teacher
from ..models.schemas import SimulationOut
from ..services.jobs import enqueue_job
from ..utils import iso, new_id, sha256_text

router = APIRouter(prefix="/api/simulations", tags=["simulations"])


@router.post("", response_model=SimulationOut, status_code=202)
async def start_simulation(request: Request, user=Depends(require_teacher)):
    """Create a fresh live lecture and replay bundled captures through the real pipeline."""
    rt = get_rt(request)
    now = iso()
    lecture_id = new_id("lec")
    device_id = new_id("dev")
    # A simulated device gets an unusable random key; it exists so status/assignment UI works identically.
    unusable_key = "sim_" + secrets.token_urlsafe(24)
    rt.db.execute(
        "INSERT INTO devices(id, name, key_hash, key_prefix, last_seen_at, created_at, revoked) VALUES(?,?,?,?,?,?,0)",
        (device_id, "Simulated Pi Zero W", sha256_text(unusable_key), "simulated", now, now),
    )
    rt.db.execute(
        "INSERT INTO lectures(id, title, course, started_at, status, created_by, device_id, is_demo, summary_status, created_at, updated_at) "
        "VALUES(?,?,?,?, 'live', ?, ?, 1, 'none', ?, ?)",
        (lecture_id, "Memory & Paging — Live Demo", "Operating Systems", now, user["id"], device_id, now, now),
    )
    await rt.events.broadcast(
        {"type": "lecture_created", "lecture_id": lecture_id, "reason": "simulation"}
    )
    enqueue_job(rt, lecture_id, "simulate", {"step_seconds": rt.settings.simulation_step_seconds})
    return {
        "lecture_id": lecture_id,
        "status": "queued",
        "message": "Simulated device is streaming sample audio and board captures through the pipeline.",
    }
