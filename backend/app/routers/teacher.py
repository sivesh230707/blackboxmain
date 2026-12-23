from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request

from ..deps import get_current_user, get_rt, require_teacher
from ..models.schemas import MessageOut, ShareOut, TeacherAnalyticsOut
from ..services.sharing import best_base_url, new_share_token, share_url
from ..utils import iso

router = APIRouter(prefix="/api", tags=["teacher"])


@router.get("/teacher/analytics", response_model=TeacherAnalyticsOut)
def teacher_analytics(request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    topic_rows = rt.db.query(
        "SELECT topic, COUNT(*) AS count FROM questions "
        "WHERE topic IS NOT NULL AND trim(topic) != '' AND lower(topic) != 'outside lecture scope' "
        "GROUP BY lower(topic) ORDER BY count DESC, topic ASC LIMIT 10"
    )
    lecture_rows = rt.db.query(
        "SELECT l.id AS lecture_id, l.title, l.course, l.started_at, l.share_token, "
        "(SELECT COUNT(*) FROM questions q WHERE q.lecture_id = l.id) AS question_count, "
        "(SELECT COUNT(*) FROM questions q WHERE q.lecture_id = l.id AND q.answered = 1) AS answered_count "
        "FROM lectures l ORDER BY l.started_at DESC, l.created_at DESC"
    )
    total = int(rt.db.scalar("SELECT COUNT(*) FROM questions") or 0)
    answered = int(rt.db.scalar("SELECT COUNT(*) FROM questions WHERE answered = 1") or 0)
    return {
        "top_topics": [{"topic": r["topic"], "count": int(r["count"])} for r in topic_rows],
        "lectures": [
            {
                "lecture_id": r["lecture_id"],
                "title": r["title"],
                "course": r["course"],
                "started_at": r["started_at"],
                "question_count": int(r["question_count"] or 0),
                "answered_count": int(r["answered_count"] or 0),
                "share_token": r.get("share_token"),
                "share_path": f"/share/{r['share_token']}" if r.get("share_token") else None,
            }
            for r in lecture_rows
        ],
        "total_questions": total,
        "answered_questions": answered,
    }


@router.post("/lectures/{lecture_id}/share", response_model=ShareOut)
def create_share(lecture_id: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    lecture = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    token = lecture.get("share_token")
    if not token:
        token = new_share_token()
        rt.db.execute(
            "UPDATE lectures SET share_token = ?, share_created_at = ?, updated_at = ? WHERE id = ?",
            (token, iso(), iso(), lecture_id),
        )
    return {"token": token, "path": f"/share/{token}", "url": share_url(request, rt, token)}


@router.delete("/lectures/{lecture_id}/share", response_model=MessageOut)
def revoke_share(lecture_id: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    lecture = rt.db.query_one("SELECT id FROM lectures WHERE id = ?", (lecture_id,))
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    rt.db.execute(
        "UPDATE lectures SET share_token = NULL, share_created_at = NULL, updated_at = ? WHERE id = ?",
        (iso(), lecture_id),
    )
    return {"message": "Share link revoked."}


@router.get("/lectures/{lecture_id}/share-link", response_model=ShareOut)
def get_share_link(lecture_id: str, request: Request, user=Depends(require_teacher)):
    rt = get_rt(request)
    lecture = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if not lecture:
        raise HTTPException(status_code=404, detail="Lecture not found.")
    token = lecture.get("share_token")
    if not token:
        raise HTTPException(status_code=404, detail="This lecture is not shared.")
    return {"token": token, "path": f"/share/{token}", "url": share_url(request, rt, token)}


_ = (get_current_user, best_base_url)
