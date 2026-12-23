from __future__ import annotations

import html
import json
import socket
from typing import Any

from ..utils import duration_label, fmt_timestamp, iso, new_token, relative_time_label
from .lecture_service import summary_out


def delete_lecture_index(rt, lecture_id: str) -> None:
    """Remove vectors, FTS rows and chunks before a lecture row is deleted."""
    try:
        rt.vectors.delete_lecture(lecture_id)
    except Exception:
        pass
    with rt.db.write() as conn:
        if rt.db.has_fts:
            conn.execute("DELETE FROM chunks_fts WHERE lecture_id = ?", (lecture_id,))
        conn.execute("DELETE FROM chunks WHERE lecture_id = ?", (lecture_id,))


def new_share_token() -> str:
    return new_token(24)


def best_base_url(request, rt) -> str:
    base = str(request.base_url).rstrip("/")
    host = base.split("://", 1)[-1].split(":", 1)[0]
    if host in ("127.0.0.1", "localhost", "::1") or rt.settings.host in ("0.0.0.0", "::"):
        try:
            ip = socket.gethostbyname(socket.gethostname())
            if ip and not ip.startswith("127."):
                port = request.url.port or rt.settings.port
                scheme = request.url.scheme
                return f"{scheme}://{ip}:{port}"
        except Exception:
            pass
    return base


def share_url(request, rt, token: str) -> str:
    return f"{best_base_url(request, rt)}/share/{token}"


def _e(value: Any) -> str:
    return html.escape(str(value if value is not None else ""))


def render_share_page(rt, lecture: dict[str, Any]) -> str:
    lid = lecture["id"]
    segs = rt.db.query(
        "SELECT start_ms, text FROM transcript_segments WHERE lecture_id = ? ORDER BY start_ms, seq", (lid,)
    )
    boards = rt.db.query(
        "SELECT kind, title, latex, description, source_text, offset_ms FROM board_items WHERE lecture_id = ? ORDER BY offset_ms, seq",
        (lid,),
    )
    summary = summary_out(rt.db.query_one("SELECT * FROM summaries WHERE lecture_id = ?", (lid,)))

    formula_items: list[dict[str, Any]] = []
    if summary and summary.get("formula_sheet"):
        formula_items = summary["formula_sheet"]
    else:
        for b in boards:
            if b["kind"] == "formula" and b.get("latex"):
                formula_items.append(
                    {
                        "name": b["title"] or "Formula",
                        "latex": b["latex"],
                        "explanation": b["description"] or "",
                        "timestamp_ms": b["offset_ms"],
                    }
                )

    formula_html = ""
    for f in formula_items:
        ts = fmt_timestamp(f.get("timestamp_ms")) if f.get("timestamp_ms") is not None else ""
        formula_html += f"""
        <article class="formula">
          <div class="formula-head"><span>{_e(f.get('name') or 'Formula')}</span><span class="ts">{_e(ts)}</span></div>
          <div class="math">$${_e(f.get('latex') or '')}$$</div>
          {f'<p>{_e(f.get("explanation") or "")}</p>' if f.get("explanation") else ''}
        </article>"""

    overview_html = f"<p>{_e(summary['overview'])}</p>" if summary and summary.get("overview") else "<p>No summary has been generated for this lecture yet.</p>"
    takeaways_html = "".join(f"<li>{_e(t)}</li>" for t in (summary or {}).get("takeaways", []))
    terms_html = ""
    for t in (summary or {}).get("key_terms", []):
        terr = f'<span class="ts">{_e(fmt_timestamp(t.get("timestamp_ms")))}</span>' if t.get("timestamp_ms") is not None else ""
        terms_html += f'<div class="term"><dt>{_e(t.get("term"))}{terr}</dt><dd>{_e(t.get("definition"))}</dd></div>'

    transcript_html = ""
    for s in segs:
        transcript_html += f'<div class="line"><span class="ts">{_e(fmt_timestamp(s["start_ms"]))}</span><p>{_e(s["text"])}</p></div>'
    if not transcript_html:
        transcript_html = '<p class="muted">No transcript was captured for this lecture.</p>'

    board_notes = [b for b in boards if b["kind"] in ("diagram", "text")]
    board_html = ""
    for b in board_notes:
        board_html += f'<div class="board-note"><span class="ts">{_e(fmt_timestamp(b["offset_ms"]))} · {_e(b["kind"].upper())}</span><h3>{_e(b["title"])}</h3><p>{_e(b["description"])}</p></div>'

    title = _e(lecture["title"])
    course = _e(lecture["course"])
    meta = " · ".join(
        x for x in [relative_time_label(lecture["started_at"]), duration_label(lecture.get("duration_seconds")), f'{len(formula_items)} formulas'] if x
    )
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex, nofollow">
<title>{title} · Blackbox notes</title>
<link rel="stylesheet" href="/share-assets/katex/katex.min.css">
<style>
  :root {{ --bg:#F7F7F5; --ink:#111111; --muted:#6B6B6B; --panel:#F3F2EF; --card:#FCFCFB; --line:#E7E7E4; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--ink); font-family:'Geist','Segoe UI',system-ui,-apple-system,sans-serif; line-height:1.6; }}
  main {{ max-width:860px; margin:0 auto; padding:48px 28px 80px; }}
  .brand {{ display:flex; align-items:center; gap:10px; font-weight:600; letter-spacing:-.02em; }}
  .brand i {{ width:14px; height:14px; border-radius:50%; background:#000; display:inline-block; }}
  .label {{ font-size:12px; font-weight:600; letter-spacing:.1em; text-transform:uppercase; color:var(--muted); }}
  header {{ margin:34px 0 30px; }}
  h1 {{ font-size:42px; line-height:1.06; letter-spacing:-.04em; margin:10px 0 12px; font-weight:600; }}
  .meta {{ color:var(--muted); font-size:14px; }}
  section {{ margin-top:34px; }}
  h2 {{ font-size:13px; font-weight:600; letter-spacing:.1em; text-transform:uppercase; color:var(--muted); margin:0 0 14px; }}
  .panel {{ background:var(--card); border:1px solid var(--line); border-radius:24px; padding:26px 28px; box-shadow:0 10px 30px rgba(17,17,17,.035); }}
  .overview {{ font-size:17px; line-height:1.65; }}
  ul.takeaways {{ margin:0; padding-left:20px; }} ul.takeaways li {{ margin:8px 0; }}
  .formula {{ background:var(--card); border:1px solid var(--line); border-radius:22px; padding:20px 22px; margin-bottom:12px; }}
  .formula-head {{ display:flex; justify-content:space-between; gap:12px; font-size:12px; font-weight:600; letter-spacing:.1em; text-transform:uppercase; color:var(--muted); }}
  .math {{ padding:14px 0 6px; overflow-x:auto; font-size:17px; }}
  .formula p {{ margin:0; color:var(--muted); font-size:14px; }}
  .ts {{ font-variant-numeric:tabular-nums; white-space:nowrap; color:var(--muted); }}
  .terms {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:12px; margin:0; }}
  .term {{ background:var(--panel); border:1px solid var(--line); border-radius:16px; padding:16px 18px; }}
  .term dt {{ font-weight:600; display:flex; justify-content:space-between; gap:8px; }} .term dd {{ margin:6px 0 0; color:var(--muted); font-size:14px; }}
  .line {{ display:grid; grid-template-columns:72px 1fr; gap:14px; padding:11px 0; border-bottom:1px solid var(--line); }}
  .line:last-child {{ border-bottom:0; }} .line p {{ margin:0; }}
  .board-note {{ padding:16px 0; border-bottom:1px solid var(--line); }} .board-note:last-child {{ border-bottom:0; }}
  .board-note h3 {{ margin:6px 0 4px; font-size:17px; letter-spacing:-.02em; }} .board-note p {{ margin:0; color:var(--muted); }}
  .muted {{ color:var(--muted); }}
  footer {{ margin-top:48px; color:var(--muted); font-size:13px; }}
  @media (max-width:640px) {{ h1 {{ font-size:32px; }} .terms {{ grid-template-columns:1fr; }} .panel {{ padding:20px; }} }}
  @media print {{ body {{ background:#fff; }} .panel,.formula {{ box-shadow:none; }} }}
</style>
</head>
<body>
<main>
  <div class="brand"><i></i>Blackbox</div>
  <header>
    <div class="label">Shared lecture notes</div>
    <h1>{title}</h1>
    <div class="meta">{course} · {_e(meta)}</div>
  </header>

  <section>
    <h2>Overview</h2>
    <div class="panel overview">{overview_html}</div>
  </section>

  {f'<section><h2>Key takeaways</h2><div class="panel"><ul class="takeaways">{takeaways_html}</ul></div></section>' if takeaways_html else ''}
  {f'<section><h2>Formula sheet</h2>{formula_html}</section>' if formula_html else ''}
  {f'<section><h2>Key terms</h2><dl class="terms">{terms_html}</dl></section>' if terms_html else ''}
  {f'<section><h2>From the board</h2><div class="panel">{board_html}</div></section>' if board_html else ''}
  <section>
    <h2>Lecture transcript</h2>
    <div class="panel">{transcript_html}</div>
  </section>
  <footer>Read-only snapshot shared from Blackbox. Available while the classroom computer is running.</footer>
</main>
<script src="/share-assets/katex/katex.min.js"></script>
<script src="/share-assets/katex/contrib/auto-render.min.js"></script>
<script>
  if (window.renderMathInElement) {{
    renderMathInElement(document.body, {{ delimiters: [{{left:'$$',right:'$$',display:true}},{{left:'\\\\(',right:'\\\\)',display:false}}], throwOnError:false }});
  }}
</script>
</body>
</html>"""
