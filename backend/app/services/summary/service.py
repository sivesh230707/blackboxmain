from __future__ import annotations

import json
import logging
from typing import Any

from ...models.ai import SummaryDraftModel
from ...utils import fmt_timestamp, iso
from ..providers import ProviderError

logger = logging.getLogger("blackbox.summary")

SUMMARY_SYSTEM = """You are an academic note editor. You write a precise, revision-ready summary of ONE recorded lecture using only the supplied transcript, board items and formulas. Never add facts that are not in the material. Reply with one JSON object matching exactly this shape:
{
  "overview": "one paragraph, 2-4 sentences, plain prose",
  "takeaways": ["4-6 concise takeaways a student should remember"],
  "key_terms": [{"term": "term", "definition": "one-sentence definition grounded in the lecture", "timestamp_ms": 0}],
  "formula_sheet": [{"name": "formula name", "latex": "clean LaTeX without $ delimiters", "explanation": "what it means and when to use it", "timestamp_ms": 0}]
}
Rules:
- Use only timestamps from the supplied material. If unsure of a timestamp use null.
- Include every distinct formula from the material in formula_sheet, preserving its LaTeX.
- Keep definitions self-contained. Do not mention 'the transcript' or 'the context'.
- Keep the overall tone calm and concrete. No markdown fences, no commentary outside JSON."""


def build_summary_context(db, lecture: dict[str, Any]) -> dict[str, Any]:
    lecture_id = lecture["id"]
    segments = db.query(
        "SELECT id, start_ms, end_ms, text FROM transcript_segments WHERE lecture_id = ? ORDER BY start_ms, seq",
        (lecture_id,),
    )
    board = db.query(
        "SELECT id, kind, title, latex, description, source_text, offset_ms FROM board_items "
        "WHERE lecture_id = ? ORDER BY offset_ms, seq",
        (lecture_id,),
    )
    formulas = [
        {
            "name": b["title"] or "Formula",
            "title": b["title"] or "Formula",
            "latex": b["latex"] or "",
            "explanation": b["description"] or "",
            "description": b["description"] or "",
            "timestamp_ms": int(b["offset_ms"] or 0),
            "timestamp": fmt_timestamp(b["offset_ms"]),
        }
        for b in board
        if b["kind"] == "formula" and b.get("latex")
    ]
    boards = [
        {
            "title": b["title"],
            "kind": b["kind"],
            "description": b["description"],
            "source_text": b["source_text"],
            "timestamp_ms": int(b["offset_ms"] or 0),
            "timestamp": fmt_timestamp(b["offset_ms"]),
        }
        for b in board
        if b["kind"] != "formula"
    ]
    transcript = [
        {
            "start_ms": int(s["start_ms"]),
            "end_ms": int(s["end_ms"]),
            "text": s["text"],
            "timestamp": fmt_timestamp(s["start_ms"]),
        }
        for s in segments
    ]
    return {
        "title": lecture["title"],
        "course": lecture["course"],
        "duration_seconds": lecture.get("duration_seconds") or 0,
        "transcript": transcript,
        "formulas": formulas,
        "boards": boards,
    }


def _summary_user_prompt(ctx: dict[str, Any]) -> str:
    transcript_lines = "\n".join(
        f"[{s['start_ms']} ms | {s['timestamp']}] {s['text']}" for s in ctx["transcript"]
    )
    formula_lines = "\n".join(
        f"[{f['timestamp_ms']} ms | {f['timestamp']}] {f['name']}: {f['latex']} — {f['explanation']}"
        for f in ctx["formulas"]
    ) or "(none)"
    board_lines = "\n".join(
        f"[{b['timestamp_ms']} ms | {b['timestamp']}] {b['kind']} '{b['title']}': {b['description']} {b.get('source_text') or ''}"
        for b in ctx["boards"]
    ) or "(none)"
    return (
        f"Lecture: {ctx['title']}\nCourse: {ctx['course']}\nDuration: {ctx['duration_seconds']} seconds\n\n"
        f"TRANSCRIPT (with ms timestamps):\n{transcript_lines or '(no transcript yet)'}\n\n"
        f"FORMULAS:\n{formula_lines}\n\n"
        f"BOARD ITEMS:\n{board_lines}\n\n"
        "Write the summary JSON now."
    )


def _sanitize_draft(draft: SummaryDraftModel, ctx: dict[str, Any]) -> dict[str, Any]:
    duration_ms = int(ctx.get("duration_seconds") or 0) * 1000
    formulas = ctx.get("formulas") or []
    by_latex = {f["latex"].strip(): f for f in formulas if f.get("latex")}
    by_name = {f["name"].strip().lower(): f for f in formulas if f.get("name")}

    def norm_ts(value: Any) -> int | None:
        try:
            ts = int(value) if value is not None else None
        except (TypeError, ValueError):
            ts = None
        if ts is None or ts < 0:
            return None
        if duration_ms and ts > duration_ms + 60_000:
            return None
        return ts

    sheet = []
    for item in draft.formula_sheet:
        source = by_latex.get(item.latex.strip()) or by_name.get(item.name.strip().lower())
        sheet.append(
            {
                "name": item.name.strip() or (source["name"] if source else "Formula"),
                "latex": item.latex.strip(),
                "explanation": item.explanation.strip(),
                # Never trust an unverifiable formula timestamp when we have the stored one.
                "timestamp_ms": int(source["timestamp_ms"]) if source else norm_ts(item.timestamp_ms),
            }
        )

    terms = []
    seen_terms: set[str] = set()
    for t in draft.key_terms:
        term = t.term.strip()
        if not term or term.lower() in seen_terms:
            continue
        seen_terms.add(term.lower())
        terms.append(
            {
                "term": term,
                "definition": t.definition.strip(),
                "timestamp_ms": norm_ts(t.timestamp_ms),
            }
        )

    takeaways = []
    for t in draft.takeaways:
        text = str(t).strip()
        if text and text not in takeaways:
            takeaways.append(text)

    return {
        "overview": draft.overview.strip(),
        "takeaways": takeaways[:8],
        "key_terms": terms[:12],
        "formula_sheet": sheet[:24],
    }


def generate_summary(rt, lecture_id: str) -> dict[str, Any]:
    """Generate and persist a lecture summary. Raises ProviderError on failure."""
    lecture = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (lecture_id,))
    if not lecture:
        raise ValueError("Lecture not found")
    ctx = build_summary_context(rt.db, lecture)
    resolved = rt.providers.resolve_llm()
    rt.db.execute(
        "UPDATE lectures SET summary_status = 'generating', summary_error = NULL, updated_at = ? WHERE id = ?",
        (iso(), lecture_id),
    )
    try:
        if not ctx["transcript"] and not ctx["formulas"] and not ctx["boards"]:
            raise ProviderError("There is no lecture content to summarise yet.")
        prompt = _summary_user_prompt(ctx)
        last_exc: Exception | None = None
        draft: SummaryDraftModel | None = None
        for attempt in range(2):
            try:
                raw = resolved.provider.generate_json("summary", SUMMARY_SYSTEM, prompt, ctx)
                draft = SummaryDraftModel.model_validate(raw)
                if draft.overview.strip():
                    break
                raise ValueError("Summary overview was empty")
            except Exception as exc:
                last_exc = exc
                if resolved.is_demo:
                    break
                logger.warning("Summary attempt %d failed: %s", attempt + 1, exc)
        if draft is None:
            raise ProviderError(f"Summary generation failed: {last_exc}")

        cleaned = _sanitize_draft(draft, ctx)
        model_label = resolved.provider.name
        if resolved.is_demo and resolved.requested != "demo":
            model_label = f"demo (fallback for {resolved.requested})"
        generated_at = iso()
        with rt.db.write() as conn:
            conn.execute(
                "INSERT INTO summaries(lecture_id, overview, takeaways_json, key_terms_json, formula_sheet_json, model, generated_at) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(lecture_id) DO UPDATE SET overview=excluded.overview, "
                "takeaways_json=excluded.takeaways_json, key_terms_json=excluded.key_terms_json, "
                "formula_sheet_json=excluded.formula_sheet_json, model=excluded.model, generated_at=excluded.generated_at",
                (
                    lecture_id,
                    cleaned["overview"],
                    json.dumps(cleaned["takeaways"]),
                    json.dumps(cleaned["key_terms"]),
                    json.dumps(cleaned["formula_sheet"]),
                    model_label,
                    generated_at,
                ),
            )
            conn.execute(
                "UPDATE lectures SET summary_status = 'ready', summary_error = NULL, updated_at = ? WHERE id = ?",
                (generated_at, lecture_id),
            )
        rt.last_llm_is_demo = resolved.is_demo
        return {
            "lecture_id": lecture_id,
            "overview": cleaned["overview"],
            "takeaways": cleaned["takeaways"],
            "key_terms": cleaned["key_terms"],
            "formula_sheet": cleaned["formula_sheet"],
            "model": model_label,
            "generated_at": generated_at,
        }
    except Exception as exc:
        rt.db.execute(
            "UPDATE lectures SET summary_status = 'failed', summary_error = ?, updated_at = ? WHERE id = ?",
            (str(exc)[:600], iso(), lecture_id),
        )
        raise
