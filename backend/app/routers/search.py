from __future__ import annotations

import time

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from ..deps import get_current_user, get_rt
from ..models.schemas import FiltersOut, SearchResponse
from ..services.retrieval import search_archive

router = APIRouter(prefix="/api/search", tags=["search"])


@router.get("", response_model=SearchResponse)
def search(
    request: Request,
    q: str = Query(default="", max_length=500),
    course: str | None = Query(default=None),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    type: str | None = Query(default=None),
    limit: int = Query(default=30, ge=1, le=100),
    user=Depends(get_current_user),
):
    rt = get_rt(request)
    if type and type not in ("transcript", "formula", "board"):
        raise HTTPException(status_code=422, detail="type must be transcript, formula or board.")
    filters = {}
    if course:
        filters["course"] = course
    if date_from:
        filters["date_from"] = date_from
    if date_to:
        filters["date_to"] = date_to
    if type:
        filters["kind"] = type
    query = q.strip()
    t0 = time.perf_counter()
    if not query:
        results = []
    else:
        results, _total = search_archive(rt, query, filters=filters or None, limit=limit)
    took_ms = int((time.perf_counter() - t0) * 1000)
    return {"query": query, "results": results, "total": len(results), "took_ms": took_ms, "filters": filters}


@router.get("/filters", response_model=FiltersOut)
def filters(request: Request, user=Depends(get_current_user)):
    rt = get_rt(request)
    courses = [
        r["course"]
        for r in rt.db.query("SELECT DISTINCT course FROM lectures ORDER BY course COLLATE NOCASE")
        if r.get("course")
    ]
    lectures = rt.db.query(
        "SELECT id, title, course, started_at FROM lectures ORDER BY started_at DESC, created_at DESC"
    )
    return {"courses": courses, "lectures": lectures}
