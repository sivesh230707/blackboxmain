from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..deps import get_current_user, get_rt
from ..models.schemas import AskIn, AskOut, QuestionOut
from ..services.providers import ProviderError
from ..services.rag import ask_lecture

router = APIRouter(prefix="/api", tags=["ask"])


@router.post("/ask", response_model=AskOut)
def ask(body: AskIn, request: Request, user=Depends(get_current_user)):
    rt = get_rt(request)
    try:
        result = ask_lecture(
            rt,
            question=body.question,
            scope=body.scope,
            lecture_id=body.lecture_id,
            user_id=user["id"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc))
    return result


@router.get("/questions", response_model=list[QuestionOut])
def list_questions(
    request: Request,
    lecture_id: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    user=Depends(get_current_user),
):
    rt = get_rt(request)
    if lecture_id:
        rows = rt.db.query(
            "SELECT * FROM questions WHERE lecture_id = ? ORDER BY created_at DESC LIMIT ?",
            (lecture_id, limit),
        )
    else:
        rows = rt.db.query("SELECT * FROM questions ORDER BY created_at DESC LIMIT ?", (limit,))
    out = []
    for r in rows:
        try:
            sources = json.loads(r.get("sources_json") or "[]")
        except Exception:
            sources = []
        out.append(
            {
                "id": r["id"],
                "lecture_id": r["lecture_id"],
                "question": r["question"],
                "answer": r["answer"],
                "answered": bool(r["answered"]),
                "sources": sources,
                "topic": r["topic"],
                "created_at": r["created_at"],
            }
        )
    return out
