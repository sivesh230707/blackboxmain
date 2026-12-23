"""Seed Blackbox with the demo accounts and lectures.

Idempotent: running it again without ``force`` leaves an existing seed untouched.
The seed goes through the same chunking / embedding / vector-store code paths as
real captured lectures, so seeded content is fully searchable and askable.
"""
from __future__ import annotations

import json
import logging
import secrets
import shutil
from datetime import timedelta
from pathlib import Path
from typing import Any

from ..config import Settings
from ..services.citations import make_context_block, source_from_block
from ..services.container import Runtime
from ..services.indexing import index_board_item, rebuild_transcript_chunks
from ..services.sharing import delete_lecture_index
from ..utils import content_hash, fmt_timestamp, iso, parse_dt, sha256_text, utcnow
from . import content as C

logger = logging.getLogger("blackbox.seed")

SAMPLES = Path(__file__).resolve().parent.parent / "assets" / "samples"

MAIN_ID = "lec_memory_paging"
PROCESSES_ID = "lec_processes_threads"
TCP_ID = "lec_tcp_congestion"
SEED_LECTURES = (MAIN_ID, PROCESSES_ID, TCP_ID)
SEED_DEVICE_ID = "dev_pi_zero_lab204"

ACCOUNTS = (
    ("usr_student_demo", "Alex Rivera", "student@blackbox.local", "student123", "student"),
    ("usr_teacher_demo", "Prof. Maya Chen", "teacher@blackbox.local", "teacher123", "teacher"),
)

EXTRA_QUESTIONS: list[dict[str, Any]] = [
    {
        "question": "What is the difference between a process and a thread?",
        "answer": "A process is a program in execution with its own address space, open files and process control block. A thread is a lighter unit of execution inside a process: threads share the address space and open files, but each has its own registers, stack and program counter.",
        "topic": "Processes vs threads",
        "sources": [(40000, "transcript", "A process is a program in execution. It needs a program counter, registers, a stack, a heap and a set of open files."), (95000, "transcript", "Threads in the same process share the address space and open files, but each has its own registers, stack and program counter.")],
    },
    {
        "question": "What are the four conditions for deadlock?",
        "answer": "Mutual exclusion, hold and wait, no preemption, and circular wait. A deadlock is possible only when all four hold at the same time, so breaking any one of them prevents deadlock.",
        "topic": "Deadlock",
        "sources": [(485000, "transcript", "A deadlock needs four conditions to hold at once: mutual exclusion, hold and wait, no preemption, and circular wait.")],
    },
    {
        "question": "How does slow start grow the congestion window?",
        "answer": "In slow start the congestion window begins at one maximum segment size and doubles every round-trip time as acknowledgements arrive, until it reaches the slow start threshold ssthresh. After that TCP switches to congestion avoidance.",
        "topic": "Congestion control",
        "sources": [(145000, "transcript", "In slow start, cwnd begins at one maximum segment size and doubles every round-trip time as acknowledgements arrive."), (145000, "formula", "cwnd(t+1) = 2 cwnd(t) while cwnd < ssthresh")],
    },
    {
        "question": "What happens on three duplicate ACKs?",
        "answer": "TCP performs a fast retransmit and fast recovery instead of waiting for a timeout, because later segments are still arriving and the network is not completely stalled.",
        "topic": "Congestion control",
        "sources": [(320000, "transcript", "On three duplicate acknowledgements TCP performs a fast retransmit and fast recovery instead of waiting for a timeout.")],
    },
]


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------
def _ensure_users(rt: Runtime) -> None:
    from ..routers.auth import hash_password

    for uid, name, email, password, role in ACCOUNTS:
        existing = rt.db.query_one("SELECT id FROM users WHERE email = ?", (email,))
        if existing:
            continue
        rt.db.execute(
            "INSERT INTO users(id, email, name, role, password_hash, created_at) VALUES(?,?,?,?,?,?)",
            (uid, email, name, role, hash_password(password), iso()),
        )
        logger.info("Seeded %s account %s", role, email)


def _ensure_device(rt: Runtime, last_seen: str) -> None:
    if rt.db.query_one("SELECT id FROM devices WHERE id = ?", (SEED_DEVICE_ID,)):
        return
    random_key = "seed_" + secrets.token_urlsafe(24)
    rt.db.execute(
        "INSERT INTO devices(id, name, key_hash, key_prefix, last_seen_at, created_at, revoked) VALUES(?,?,?,?,?,?,0)",
        (SEED_DEVICE_ID, "Pi Zero W · OS Lab 204", sha256_text(random_key), "seed", last_seen, last_seen),
    )


def _remove_seeded_lectures(rt: Runtime) -> None:
    for lid in SEED_LECTURES:
        row = rt.db.query_one("SELECT id FROM lectures WHERE id = ?", (lid,))
        if not row:
            continue
        delete_lecture_index(rt, lid)
        rt.db.execute("DELETE FROM questions WHERE lecture_id = ?", (lid,))
        rt.db.execute("DELETE FROM lectures WHERE id = ?", (lid,))
        folder = rt.settings.uploads_dir / lid
        if folder.exists():
            shutil.rmtree(folder, ignore_errors=True)


def _ended_from_start(start_ms: int, transcript: list[tuple[int, str]], fallback_seconds: int) -> int:
    return int(fallback_seconds * 1000)


def _insert_transcript(
    rt: Runtime,
    lecture_id: str,
    key: str,
    transcript: list[tuple[int, str]],
    duration_seconds: int,
    capture_id: str | None = None,
) -> None:
    now = iso()
    rows = []
    for i, (start_s, text) in enumerate(transcript):
        nxt = transcript[i + 1][0] if i + 1 < len(transcript) else min(duration_seconds, start_s + 28)
        start_ms = int(start_s * 1000)
        end_ms = int(max(nxt, start_s + 4) * 1000) - 400
        if i + 1 >= len(transcript):
            end_ms = min(duration_seconds, start_s + 22) * 1000
        rows.append((f"seg_{key}_{i:03d}", lecture_id, capture_id, i, start_ms, max(end_ms, start_ms + 1200), text, now))
    with rt.db.write() as conn:
        conn.executemany(
            "INSERT INTO transcript_segments(id, lecture_id, capture_id, seq, start_ms, end_ms, text, created_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            rows,
        )


def _insert_board(
    rt: Runtime,
    lecture_id: str,
    key: str,
    board: list[dict[str, Any]],
    captures: list[dict[str, Any]] | None,
    started_at: str,
) -> list[dict[str, Any]]:
    """Insert board items (and their source captures/images). Returns inserted formula rows."""
    now = iso()
    started = parse_dt(started_at)
    capture_by_key: dict[str, dict[str, Any]] = {}
    for cap in captures or []:
        cid = f"cap_seed_{key}_{cap['key']}"
        src = SAMPLES / cap["image"]
        folder = rt.settings.uploads_dir / lecture_id / "images"
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"seed_{cap['image']}"
        shutil.copyfile(src, dest)
        captured_at = iso(started + timedelta(seconds=cap["offset"]))
        rt.db.execute(
            "INSERT INTO captures(id, lecture_id, device_id, kind, captured_at, offset_ms, file_path, original_name, "
            "client_capture_id, status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                cid, lecture_id, None, "image", captured_at, int(cap["offset"] * 1000), str(dest), cap["name"],
                f"seed-{key}-{cap['key']}", "done", now, now,
            ),
        )
        capture_by_key[cap["key"]] = {"id": cid, "path": str(dest), "offset": cap["offset"]}

    inserted: list[dict[str, Any]] = []
    formulas: list[dict[str, Any]] = []
    seq = 0
    for item in board:
        offset_ms = int(item["offset"] * 1000)
        kind = item["kind"]
        title = item.get("title") or ("Formula" if kind == "formula" else "Board note")
        latex = item.get("latex")
        description = item.get("description") or ""
        source_text = item.get("source_text")
        cap = capture_by_key.get(item.get("capture") or "")
        capture_id = cap["id"] if cap else None
        image_path = cap["path"] if cap else None
        chash = content_hash(kind, title, latex or "", description, source_text or "")
        bid = f"bd_{key}_{seq:02d}"
        row = {
            "id": bid, "lecture_id": lecture_id, "capture_id": capture_id, "offset_ms": offset_ms,
            "kind": kind, "title": title, "latex": latex, "description": description,
            "image_path": image_path, "source_text": source_text, "seq": seq, "content_hash": chash,
            "created_at": now,
        }
        rt.db.execute(
            "INSERT INTO board_items(id, lecture_id, capture_id, offset_ms, kind, title, latex, description, image_path, "
            "source_text, seq, content_hash, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (bid, lecture_id, capture_id, offset_ms, kind, title, latex, description, image_path, source_text, seq, chash, now),
        )
        inserted.append(row)
        seq += 1
        if kind == "formula" and latex:
            formulas.append(row)
    return formulas  # type: ignore[return-value]


def _insert_summary(rt: Runtime, lecture_id: str, summary: dict[str, Any], formulas: list[dict[str, Any]], generated_at: str) -> None:
    sheet = [
        {
            "name": f["title"],
            "latex": f["latex"],
            "explanation": f["description"],
            "timestamp_ms": int(f["offset_ms"]),
        }
        for f in sorted(formulas, key=lambda r: r["offset_ms"])
    ]
    rt.db.execute(
        "INSERT INTO summaries(lecture_id, overview, takeaways_json, key_terms_json, formula_sheet_json, model, generated_at) "
        "VALUES(?,?,?,?,?,?,?)",
        (
            lecture_id,
            summary["overview"],
            json.dumps(summary["takeaways"], ensure_ascii=False),
            json.dumps(summary["key_terms"], ensure_ascii=False),
            json.dumps(sheet, ensure_ascii=False),
            "demo-seed",
            generated_at,
        ),
    )


def _resolve_source(rt: Runtime, lecture_id: str, ts_ms: int, kind: str, quote: str) -> dict[str, Any]:
    base = (
        "SELECT c.id AS chunk_id, c.lecture_id, c.kind, c.text, c.start_ms, c.end_ms, c.topic, "
        "l.title AS lecture_title, l.course FROM chunks c JOIN lectures l ON l.id = c.lecture_id "
        "WHERE c.lecture_id = ? AND c.kind = ? "
    )
    if kind == "transcript":
        row = rt.db.query_one(
            base + "AND c.start_ms <= ? AND c.end_ms >= ? ORDER BY c.start_ms DESC LIMIT 1",
            (lecture_id, kind, ts_ms, ts_ms),
        )
    else:
        row = rt.db.query_one(base + "AND c.start_ms = ? ORDER BY c.rowid ASC LIMIT 1", (lecture_id, kind, ts_ms))
    if not row:
        # Fall back to the closest chunk of the requested kind so seeds never carry dangling ids.
        row = rt.db.query_one(base + "ORDER BY abs(c.start_ms - ?) ASC LIMIT 1", (lecture_id, kind, ts_ms))
    if not row:
        raise RuntimeError(f"No {kind} chunk near {fmt_timestamp(ts_ms)} in {lecture_id}")
    block = make_context_block("S1", row)
    return source_from_block(block, quote).as_dict()


def _insert_questions(
    rt: Runtime,
    lecture_id: str,
    questions: list[dict[str, Any]],
    *,
    base_time,
    spacing_minutes: int = 3,
) -> None:
    user_id = "usr_student_demo"
    total = len(questions)
    for i, q in enumerate(questions):
        created = iso(base_time - timedelta(minutes=spacing_minutes * (total - i)))
        sources = []
        for j, (ts_ms, kind, quote) in enumerate(q.get("sources", [])):
            src = _resolve_source(rt, lecture_id, int(ts_ms), kind, quote)
            src["ref"] = f"S{j + 1}"
            sources.append(src)
        answered = q.get("answered", True)
        rt.db.execute(
            "INSERT INTO questions(id, lecture_id, user_id, scope, question, answer, answered, sources_json, topic, created_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?)",
            (
                f"q_seed_{lecture_id}_{i:02d}", lecture_id, user_id, "lecture", q["question"], q["answer"],
                1 if answered else 0, json.dumps(sources, ensure_ascii=False), q.get("topic"), created,
            ),
        )


# ---------------------------------------------------------------------------
# public API
# ---------------------------------------------------------------------------
def seed_into_runtime(rt: Runtime, *, force: bool = False) -> dict[str, Any]:
    """Seed an existing Runtime (used by the backend lifespan on first run)."""
    _ensure_users(rt)
    now = utcnow()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

    if not force and rt.db.query_one("SELECT id FROM lectures WHERE id = ?", (MAIN_ID,)):
        return {"status": "skipped", "reason": "Demo lecture already exists", "lecture_id": MAIN_ID}

    if force:
        _remove_seeded_lectures(rt)

    # ---- main lecture timing: ends before "now" and stays on today's UTC date ----
    start_dt = now - timedelta(minutes=58)
    if start_dt.date() != now.date():
        start_dt = today_start + timedelta(minutes=1)
    main_duration = 52 * 60
    main_end = start_dt + timedelta(seconds=main_duration)
    _ensure_device(rt, iso(now - timedelta(hours=2)))
    created = iso(now)

    # ---- Lecture 1: Memory & Paging ----
    with rt.db.write() as conn:
        conn.execute(
            "INSERT INTO lectures(id, title, course, started_at, ended_at, duration_seconds, status, created_by, device_id, "
            "is_demo, audio_available, summary_status, summary_error, created_at, updated_at) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                MAIN_ID, "Lecture 14: Memory & Paging", "Operating Systems", iso(start_dt), iso(main_end), main_duration,
                "completed", "usr_teacher_demo", SEED_DEVICE_ID, 1, 0, "ready", None, created, iso(now),
            ),
        )
    # capture_id in transcript segments references captures; create a virtual audio capture row for provenance.
    audio_cap = f"cap_seed_memory"
    rt.db.execute(
        "INSERT INTO captures(id, lecture_id, device_id, kind, captured_at, offset_ms, file_path, original_name, client_capture_id, "
        "status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            audio_cap, MAIN_ID, SEED_DEVICE_ID, "audio", iso(start_dt), 0, str(SAMPLES / "sample_1_intro.wav"),
            "lecture_14_full_recording (seed fixture)", "seed-memory-audio", "done", created, created,
        ),
    )
    _insert_transcript(rt, MAIN_ID, "memory", C.MEMORY_TRANSCRIPT, main_duration, capture_id=audio_cap)
    formulas = _insert_board(rt, MAIN_ID, "memory", C.MEMORY_BOARD, C.MEMORY_CAPTURES, iso(start_dt))
    assert len(formulas) == 18, f"Expected 18 formulas, got {len(formulas)}"
    rebuild_transcript_chunks(rt, MAIN_ID)
    for row in rt.db.query("SELECT * FROM board_items WHERE lecture_id = ? ORDER BY seq", (MAIN_ID,)):
        index_board_item(rt, MAIN_ID, row, "Operating Systems")
    _insert_summary(rt, MAIN_ID, C.MEMORY_SUMMARY, formulas, iso(main_end))
    q_base = max(now, main_end + timedelta(minutes=1))
    _insert_questions(rt, MAIN_ID, C.MEMORY_QUESTIONS, base_time=q_base, spacing_minutes=2)

    # ---- Lecture 2: Processes & Threads (yesterday) ----
    if not force and rt.db.query_one("SELECT id FROM lectures WHERE id = ?", (PROCESSES_ID,)):
        pass
    else:
        p_start = (now - timedelta(days=1)).replace(microsecond=0)
        p_duration = 46 * 60
        p_end = p_start + timedelta(seconds=p_duration)
        p_created = iso(p_start)
        rt.db.execute(
            "INSERT INTO lectures(id, title, course, started_at, ended_at, duration_seconds, status, created_by, device_id, "
            "is_demo, audio_available, summary_status, summary_error, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (PROCESSES_ID, "Lecture 13: Processes & Threads", "Operating Systems", iso(p_start), iso(p_end), p_duration,
             "completed", "usr_teacher_demo", None, 1, 0, "ready", None, p_created, iso(p_end)),
        )
        _insert_transcript(rt, PROCESSES_ID, "processes", C.PROCESSES_TRANSCRIPT, p_duration)
        p_formulas = _insert_board(rt, PROCESSES_ID, "processes", C.PROCESSES_BOARD, None, iso(p_start))
        rebuild_transcript_chunks(rt, PROCESSES_ID)
        for row in rt.db.query("SELECT * FROM board_items WHERE lecture_id = ? ORDER BY seq", (PROCESSES_ID,)):
            index_board_item(rt, PROCESSES_ID, row, "Operating Systems")
        _insert_summary(rt, PROCESSES_ID, C.PROCESSES_SUMMARY, p_formulas, iso(p_end))
        _insert_questions(rt, PROCESSES_ID, EXTRA_QUESTIONS[:2], base_time=max(now - timedelta(hours=3), p_end + timedelta(minutes=5)), spacing_minutes=4)

    # ---- Lecture 3: TCP Congestion Control (4 days ago) ----
    if not force and rt.db.query_one("SELECT id FROM lectures WHERE id = ?", (TCP_ID,)):
        pass
    else:
        t_start = (now - timedelta(days=4)).replace(microsecond=0)
        t_duration = 44 * 60
        t_end = t_start + timedelta(seconds=t_duration)
        t_created = iso(t_start)
        rt.db.execute(
            "INSERT INTO lectures(id, title, course, started_at, ended_at, duration_seconds, status, created_by, device_id, "
            "is_demo, audio_available, summary_status, summary_error, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (TCP_ID, "Lecture 8: TCP Congestion Control", "Computer Networks", iso(t_start), iso(t_end), t_duration,
             "completed", "usr_teacher_demo", None, 1, 0, "ready", None, t_created, iso(t_end)),
        )
        _insert_transcript(rt, TCP_ID, "tcp", C.TCP_TRANSCRIPT, t_duration)
        t_formulas = _insert_board(rt, TCP_ID, "tcp", C.TCP_BOARD, None, iso(t_start))
        rebuild_transcript_chunks(rt, TCP_ID)
        for row in rt.db.query("SELECT * FROM board_items WHERE lecture_id = ? ORDER BY seq", (TCP_ID,)):
            index_board_item(rt, TCP_ID, row, "Computer Networks")
        _insert_summary(rt, TCP_ID, C.TCP_SUMMARY, t_formulas, iso(t_end))
        _insert_questions(rt, TCP_ID, EXTRA_QUESTIONS[2:], base_time=max(now - timedelta(hours=2), t_end + timedelta(minutes=5)), spacing_minutes=4)

    rt.db.set_setting("seeded_at", iso(now))
    result = {
        "status": "seeded",
        "lectures": [MAIN_ID, PROCESSES_ID, TCP_ID],
        "embedding_backend": rt.embeddings.backend,
        "vectors": rt.vector_count(),
        "chunks": int(rt.db.scalar("SELECT COUNT(*) FROM chunks") or 0),
        "formula_count": len(formulas),
    }
    logger.info("Seed complete: %s", result)
    return result


def seed_demo(settings: Settings, *, force: bool = False) -> dict[str, Any]:
    rt = Runtime(settings)
    return seed_into_runtime(rt, force=force)


def ensure_seeded(rt: Runtime) -> dict[str, Any]:
    """Called at backend startup: seed on first run when the database has no lectures."""
    try:
        if rt.db.query_one("SELECT id FROM lectures LIMIT 1") is not None:
            return {"status": "present"}
        return seed_into_runtime(rt, force=False)
    except Exception as exc:  # seeding must never prevent the backend from starting
        logger.exception("Auto-seed failed: %s", exc)
        return {"status": "error", "error": str(exc)}


_ = (_ended_from_start,)
