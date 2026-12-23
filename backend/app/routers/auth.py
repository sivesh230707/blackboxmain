from __future__ import annotations

import sqlite3
from datetime import timedelta

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, Header, HTTPException, Request

from ..deps import get_current_user, get_rt
from ..models.schemas import AuthResponse, LoginIn, MeOut, RegisterIn, UserOut
from ..utils import iso, new_token, sha256_text, utcnow

router = APIRouter(prefix="/api/auth", tags=["auth"])
_hasher = PasswordHasher()
SESSION_DAYS = 30


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def create_session(rt, user_id: str) -> str:
    token = new_token(32)
    now = utcnow()
    rt.db.execute(
        "INSERT INTO sessions(token_hash, user_id, created_at, expires_at) VALUES(?,?,?,?)",
        (sha256_text(token), user_id, iso(now), iso(now + timedelta(days=SESSION_DAYS))),
    )
    return token


@router.post("/register", response_model=AuthResponse, status_code=201)
def register(body: RegisterIn, request: Request):
    rt = get_rt(request)
    email = body.email.strip().lower()
    user_id = "usr_" + new_token(12).replace("-", "").replace("_", "")[:16]
    now = iso()
    try:
        rt.db.execute(
            "INSERT INTO users(id, email, name, role, password_hash, created_at) VALUES(?,?,?,?,?,?)",
            (user_id, email, body.name.strip(), body.role, hash_password(body.password), now),
        )
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="An account with that email already exists.")
    user = rt.db.query_one("SELECT id, email, name, role, created_at FROM users WHERE id = ?", (user_id,))
    token = create_session(rt, user_id)
    return {"token": token, "user": user}


@router.post("/login", response_model=AuthResponse)
def login(body: LoginIn, request: Request):
    rt = get_rt(request)
    email = body.email.strip().lower()
    row = rt.db.query_one("SELECT * FROM users WHERE email = ?", (email,))
    if not row or not verify_password(row["password_hash"], body.password):
        raise HTTPException(status_code=401, detail="Email or password is incorrect.")
    token = create_session(rt, row["id"])
    user = {k: row[k] for k in ("id", "email", "name", "role", "created_at")}
    return {"token": token, "user": user}


@router.post("/logout")
def logout(request: Request, authorization: str | None = Header(default=None), user=Depends(get_current_user)):
    rt = get_rt(request)
    if authorization and authorization.lower().startswith("bearer "):
        rt.db.execute("DELETE FROM sessions WHERE token_hash = ?", (sha256_text(authorization[7:].strip()),))
    return {"message": "Signed out."}


@router.get("/me", response_model=MeOut)
def me(user=Depends(get_current_user)):
    return {"user": user}


__all__ = ["router", "hash_password", "verify_password", "UserOut"]
