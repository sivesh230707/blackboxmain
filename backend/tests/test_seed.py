from __future__ import annotations

from app.seed.run import MAIN_ID, PROCESSES_ID, SEED_LECTURES, TCP_ID, seed_into_runtime


def test_seed_is_complete_and_idempotent(rt):
    first = seed_into_runtime(rt, force=False)
    assert first["status"] == "seeded"
    assert first["formula_count"] == 18
    assert first["lectures"] == [MAIN_ID, PROCESSES_ID, TCP_ID]

    counts = {
        "lectures": rt.db.scalar("SELECT COUNT(*) FROM lectures"),
        "segments": rt.db.scalar("SELECT COUNT(*) FROM transcript_segments WHERE lecture_id = ?", (MAIN_ID,)),
        "board": rt.db.scalar("SELECT COUNT(*) FROM board_items WHERE lecture_id = ?", (MAIN_ID,)),
        "formulas": rt.db.scalar("SELECT COUNT(*) FROM board_items WHERE lecture_id = ? AND kind = 'formula'", (MAIN_ID,)),
        "questions": rt.db.scalar("SELECT COUNT(*) FROM questions WHERE lecture_id = ?", (MAIN_ID,)),
        "refused": rt.db.scalar("SELECT COUNT(*) FROM questions WHERE lecture_id = ? AND answered = 0", (MAIN_ID,)),
        "chunks": rt.db.scalar("SELECT COUNT(*) FROM chunks"),
        "vectors": rt.vector_count(),
        "summaries": rt.db.scalar("SELECT COUNT(*) FROM summaries"),
        "users": rt.db.scalar("SELECT COUNT(*) FROM users"),
        "devices": rt.db.scalar("SELECT COUNT(*) FROM devices"),
    }
    assert counts["lectures"] == 3
    assert counts["segments"] == 72
    assert counts["board"] == 23
    assert counts["formulas"] == 18
    assert counts["questions"] == 18
    assert counts["refused"] == 1
    assert counts["chunks"] == counts["vectors"] > 100
    assert counts["summaries"] == 3
    assert counts["users"] == 2
    assert counts["devices"] == 1

    # Seeded question sources must point at real chunks with consistent timestamps.
    sources_rows = rt.db.query("SELECT sources_json FROM questions WHERE lecture_id = ?", (MAIN_ID,))
    import json

    for row in sources_rows:
        for src in json.loads(row["sources_json"]):
            chunk = rt.db.query_one("SELECT id, lecture_id, kind, start_ms FROM chunks WHERE id = ?", (src["chunk_id"],))
            assert chunk is not None, src
            assert chunk["lecture_id"] == MAIN_ID
            assert chunk["start_ms"] == src["timestamp_ms"]
            assert src["timestamp_ms"] == int(src["seconds"] * 1000)

    # Every seeded formula is indexed as a formula chunk and present on the summary sheet.
    formula_ids = {r["id"] for r in rt.db.query("SELECT id FROM board_items WHERE lecture_id = ? AND kind = 'formula'", (MAIN_ID,))}
    indexed_sources = {r["source_id"] for r in rt.db.query("SELECT source_id FROM chunks WHERE lecture_id = ? AND kind = 'formula'", (MAIN_ID,))}
    assert formula_ids == indexed_sources
    sheet = json.loads(rt.db.query_one("SELECT formula_sheet_json FROM summaries WHERE lecture_id = ?", (MAIN_ID,))["formula_sheet_json"])
    assert len(sheet) == 18

    # Running again is a no-op...
    second = seed_into_runtime(rt, force=False)
    assert second["status"] == "skipped"
    assert rt.db.scalar("SELECT COUNT(*) FROM lectures") == 3
    assert rt.db.scalar("SELECT COUNT(*) FROM chunks") == counts["chunks"]

    # ...and force=True rebuilds without duplicating anything.
    third = seed_into_runtime(rt, force=True)
    assert third["status"] == "seeded"
    assert rt.db.scalar("SELECT COUNT(*) FROM lectures") == 3
    assert rt.db.scalar("SELECT COUNT(*) FROM chunks") == counts["chunks"]
    assert rt.db.scalar("SELECT COUNT(*) FROM questions WHERE lecture_id = ?", (MAIN_ID,)) == 18
    _ = SEED_LECTURES


def test_seeded_lecture_dates_and_durations(rt):
    seed_into_runtime(rt)
    main = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (MAIN_ID,))
    assert main["duration_seconds"] == 52 * 60
    assert main["started_at"][:10] == main["updated_at"][:10]
    assert main["audio_available"] == 0
    processes = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (PROCESSES_ID,))
    tcp = rt.db.query_one("SELECT * FROM lectures WHERE id = ?", (TCP_ID,))
    assert processes["started_at"] > tcp["started_at"]
    assert processes["course"] == "Operating Systems" and tcp["course"] == "Computer Networks"
