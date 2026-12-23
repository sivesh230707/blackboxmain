from __future__ import annotations

import secrets
from fastapi import APIRouter, Depends, HTTPException, Request

from ..deps import get_rt, require_local_admin, require_teacher
from ..models.schemas import DeviceCreateIn, DeviceCreatedOut, DeviceOut, MessageOut
from ..services.lecture_service import device_out
from ..utils import iso, new_id, sha256_text

router = APIRouter(prefix="/api/devices", tags=["devices"])


def _new_key() -> tuple[str, str, str]:
    key = "bbx_" + secrets.token_urlsafe(24)
    return key, sha256_text(key), key[:10] + "…"


@router.get("", response_model=list[DeviceOut], dependencies=[Depends(require_local_admin)])
def list_devices(request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    rows = rt.db.query("SELECT * FROM devices ORDER BY created_at DESC")
    return [device_out(r) for r in rows]


@router.post("", response_model=DeviceCreatedOut, status_code=201, dependencies=[Depends(require_local_admin)])
async def create_device(body: DeviceCreateIn, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    if body.lecture_id:
        lec = rt.db.query_one("SELECT id FROM lectures WHERE id = ?", (body.lecture_id,))
        if not lec:
            raise HTTPException(status_code=404, detail="Lecture not found.")
    key, key_hash, prefix = _new_key()
    did = new_id("dev")
    now = iso()
    rt.db.execute(
        "INSERT INTO devices(id, name, key_hash, key_prefix, last_seen_at, created_at, revoked) VALUES(?,?,?,?,?,?,0)",
        (did, body.name.strip(), key_hash, prefix, None, now),
    )
    if body.lecture_id:
        rt.db.execute("UPDATE lectures SET device_id = ?, updated_at = ? WHERE id = ?", (did, now, body.lecture_id))
    row = rt.db.query_one("SELECT * FROM devices WHERE id = ?", (did,))
    out = device_out(row)
    out["api_key"] = key
    return out


@router.post("/{device_id}/rotate", response_model=DeviceCreatedOut, dependencies=[Depends(require_local_admin)])
async def rotate_device_key(device_id: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    row = rt.db.query_one("SELECT * FROM devices WHERE id = ?", (device_id,))
    if not row or row.get("revoked"):
        raise HTTPException(status_code=404, detail="Device not found.")
    key, key_hash, prefix = _new_key()
    rt.db.execute(
        "UPDATE devices SET key_hash = ?, key_prefix = ?, last_seen_at = NULL WHERE id = ?",
        (key_hash, prefix, device_id),
    )
    fresh = rt.db.query_one("SELECT * FROM devices WHERE id = ?", (device_id,))
    out = device_out(fresh)
    out["api_key"] = key
    return out


@router.delete("/{device_id}", response_model=MessageOut, dependencies=[Depends(require_local_admin)])
async def revoke_device(device_id: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    row = rt.db.query_one("SELECT id FROM devices WHERE id = ?", (device_id,))
    if not row:
        raise HTTPException(status_code=404, detail="Device not found.")
    rt.db.execute("UPDATE devices SET revoked = 1, last_seen_at = NULL WHERE id = ?", (device_id,))
    return {"message": "Device key revoked."}
