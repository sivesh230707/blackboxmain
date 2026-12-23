from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import Depends, Header, HTTPException, Request, status

from .utils import iso, parse_dt, sha256_text, utcnow


def get_rt(request: Request):
    return request.app.state.rt


def _user_from_token(rt, token: str | None) -> dict[str, Any] | None:
    if not token:
        return None
    token_hash = sha256_text(token.strip())
    row = rt.db.query_one(
        "SELECT s.expires_at, u.id, u.email, u.name, u.role, u.created_at "
        "FROM sessions s JOIN users u ON u.id = s.user_id WHERE s.token_hash = ?",
        (token_hash,),
    )
    if not row:
        return None
    try:
        if parse_dt(row["expires_at"]) <= utcnow():
            rt.db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            return None
    except Exception:
        return None
    return {
        "id": row["id"],
        "email": row["email"],
        "name": row["name"],
        "role": row["role"],
        "created_at": row["created_at"],
    }


def get_current_user(
    request: Request,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    rt = get_rt(request)
    token = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    user = _user_from_token(rt, token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sign in to continue.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def get_current_user_flexible(
    request: Request,
    token: str | None = None,
    authorization: str | None = Header(default=None),
) -> dict[str, Any]:
    """Auth for media URLs where <img>/<audio> cannot attach an Authorization header."""
    rt = get_rt(request)
    raw = token
    if not raw and authorization and authorization.lower().startswith("bearer "):
        raw = authorization[7:].strip()
    user = _user_from_token(rt, raw)
    if not user:
        raise HTTPException(status_code=401, detail="Sign in to continue.")
    return user


def require_teacher(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user.get("role") != "teacher":
        raise HTTPException(status_code=403, detail="This action is available to teachers only.")
    return user


def is_local_request(request: Request) -> bool:
    host = (request.client.host if request.client else "") or ""
    if host in ("127.0.0.1", "::1", "localhost", "testclient"):
        return True
    if request.app.state.rt.settings.dev_mode:
        return True
    return request.headers.get("x-blackbox-desktop") == "1"


def require_local_admin(request: Request) -> None:
    rt = get_rt(request)
    # Dev mode / loopback. LAN clients cannot change provider keys or devices.
    if not is_local_request(request) and not rt.settings.dev_mode:
        raise HTTPException(status_code=403, detail="This setting can only be changed on the desktop running Blackbox.")


def get_device(
    request: Request,
    x_device_key: str | None = Header(default=None, alias="X-Device-Key"),
) -> dict[str, Any]:
    rt = get_rt(request)
    if not x_device_key:
        raise HTTPException(status_code=401, detail="Missing X-Device-Key header.")
    key_hash = sha256_text(x_device_key.strip())
    device = rt.db.query_one("SELECT * FROM devices WHERE key_hash = ? AND revoked = 0", (key_hash,))
    if not device:
        raise HTTPException(status_code=401, detail="Invalid or revoked device API key.")
    return device


def touch_device(rt, device_id: str) -> None:
    rt.db.execute("UPDATE devices SET last_seen_at = ? WHERE id = ?", (iso(), device_id))


def db_integrity_error(exc: sqlite3.IntegrityError) -> HTTPException:
    return HTTPException(status_code=409, detail=f"Conflict: {exc}")
