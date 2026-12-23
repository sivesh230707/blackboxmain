from __future__ import annotations

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from ..deps import get_rt
from ..services.sharing import render_share_page

router = APIRouter(tags=["sharing"])


@router.get("/share/{token}", response_class=HTMLResponse)
def share_page(token: str, request: Request):
    rt = get_rt(request)
    lecture = rt.db.query_one("SELECT * FROM lectures WHERE share_token = ?", (token,))
    if not lecture:
        return HTMLResponse(
            "<!doctype html><html><body style='font-family:system-ui;background:#F7F7F5;color:#111;padding:48px'>"
            "<h1 style='letter-spacing:-.03em'>This shared lecture is no longer available.</h1>"
            "<p style='color:#6B6B6B'>The teacher may have revoked the link.</p></body></html>",
            status_code=404,
        )
    return HTMLResponse(render_share_page(rt, lecture))
