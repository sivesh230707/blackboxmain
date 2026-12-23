from __future__ import annotations

from app.db import Database
from app.services.indexing import index_board_item, rebuild_transcript_chunks
from app.services import retrieval as R
from app.services.retrieval import (
    RRF_K,
    has_supporting_hits,
    hybrid_retrieve,
    keyword_search,
    make_snippet,
    search_archive,
)
from app.services.sharing import delete_lecture_index
from app.utils import iso, utcnow


def make_lecture(rt, lid: str, title: str, course: str, days_ago: int = 0) -> None:
    from datetime import timedelta

    now = iso(utcnow() - timedelta(days=days_ago))
    rt.db.execute(
        "INSERT INTO lectures(id, title, course, started_at, status, summary_status, created_at, updated_at) "
        "VALUES(?,?,?,?, 'completed', 'none', ?, ?)",
        (lid, title, course, now, now, now),
    )


def add_transcript(rt, lid: str, lines: list[tuple[int, str]]) -> None:
    now = iso()
    with rt.db.write() as conn:
        for i, (start_ms, text) in enumerate(lines):
            conn.execute(
                "INSERT INTO transcript_segments(id, lecture_id, seq, start_ms, end_ms, text, created_at) VALUES(?,?,?,?,?,?,?)",
                (f"seg_{lid}_{i}", lid, i, start_ms, start_ms + 4000, text, now),
            )
    rebuild_transcript_chunks(rt, lid)


def add_board(rt, lid: str, course: str, items: list[dict]) -> None:
    now = iso()
    for i, it in enumerate(items):
        bid = f"bd_{lid}_{i}"
        item = {
            "id": bid, "lecture_id": lid, "capture_id": None, "offset_ms": it["offset_ms"], "kind": it["kind"],
            "title": it.get("title", ""), "latex": it.get("latex"), "description": it.get("description", ""),
            "image_path": None, "source_text": it.get("source_text"), "seq": i,
            "content_hash": f"hash_{lid}_{i}", "created_at": now,
        }
        rt.db.execute(
            "INSERT INTO board_items(id, lecture_id, capture_id, offset_ms, kind, title, latex, description, image_path, "
            "source_text, seq, content_hash, created_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (bid, lid, None, item["offset_ms"], item["kind"], item["title"], item["latex"], item["description"],
             None, item["source_text"], i, item["content_hash"], now),
        )
        index_board_item(rt, lid, item, course)


def seed_two_lectures(rt) -> None:
    make_lecture(rt, "lec_os", "Memory & Paging", "Operating Systems", days_ago=0)
    add_transcript(
        rt, "lec_os",
        [
            (0, "Paging divides virtual memory into fixed-size pages and physical memory into frames."),
            (60000, "The TLB caches recent page table translations so most accesses avoid a page table walk."),
            (300000, "Belady's anomaly means FIFO can produce more page faults when given more frames."),
        ],
    )
    add_board(
        rt, "lec_os", "Operating Systems",
        [
            {"offset_ms": 90000, "kind": "formula", "title": "Effective Access Time (EAT)",
             "latex": r"\mathrm{EAT} = (1-p)(t_{\mathrm{TLB}} + t_{\mathrm{mem}}) + p(t_{\mathrm{TLB}} + t_{\mathrm{fault}})",
             "description": "Average memory access time including the page fault rate p."},
            {"offset_ms": 100000, "kind": "diagram", "title": "Address translation",
             "description": "Page number indexes the page table to give a frame number while the offset passes through."},
        ],
    )
    make_lecture(rt, "lec_net", "TCP Congestion Control", "Computer Networks", days_ago=5)
    add_transcript(
        rt, "lec_net",
        [
            (0, "Slow start doubles the congestion window every round trip time until ssthresh."),
            (30000, "The congestion window limits how much unacknowledged data is in flight."),
        ],
    )


def test_keyword_search_matches_and_ranks(rt):
    seed_two_lectures(rt)
    rows = keyword_search(rt.db, "Belady anomaly FIFO", limit=5)
    assert rows
    assert "Belady" in rows[0]["text"]
    assert rows[0]["lecture_title"] == "Memory & Paging"


def test_keyword_search_respects_lecture_and_filters(rt):
    seed_two_lectures(rt)
    assert keyword_search(rt.db, "congestion window", limit=5, lecture_id="lec_os") == []
    rows = keyword_search(rt.db, "congestion window", limit=5, filters={"course": "Computer Networks"})
    assert rows and all(r["lecture_id"] == "lec_net" for r in rows)
    rows = keyword_search(rt.db, "page", limit=10, filters={"kind": "formula"})
    assert rows and all(r["kind"] == "formula" for r in rows)


def test_keyword_search_empty_and_stopword_only_queries(rt):
    seed_two_lectures(rt)
    assert keyword_search(rt.db, "", limit=5) == []
    assert keyword_search(rt.db, "the and of", limit=5) == []


def test_hybrid_retrieval_returns_sorted_fused_results(rt):
    seed_two_lectures(rt)
    hits = hybrid_retrieve(rt, "effective access time page fault", lecture_id="lec_os", limit=5)
    assert hits
    scores = [h.score for h in hits]
    assert scores == sorted(scores, reverse=True)
    assert all(h.lecture_id == "lec_os" for h in hits)
    top = hits[0]
    assert top.kind == "formula" and "EAT" in top.text
    assert top.timestamp == "[01:30]"


def test_hybrid_retrieval_lecture_scope_hides_other_lectures(rt):
    seed_two_lectures(rt)
    hits = hybrid_retrieve(rt, "congestion window slow start", lecture_id="lec_os", limit=10)
    assert all(h.lecture_id == "lec_os" for h in hits)
    hits = hybrid_retrieve(rt, "congestion window slow start", limit=10)
    assert hits and hits[0].lecture_id == "lec_net"


def test_hybrid_retrieval_filters_by_kind_and_course(rt):
    seed_two_lectures(rt)
    hits = hybrid_retrieve(rt, "page table frame offset", filters={"kind": "formula"}, limit=10)
    assert hits and all(h.kind == "formula" for h in hits)
    hits = hybrid_retrieve(rt, "window", filters={"course": "Computer Networks"}, limit=10)
    assert hits and all(h.lecture_id == "lec_net" for h in hits)


def test_rrf_fusion_formula_prefers_agreement_between_rankers(rt, monkeypatch):
    seed_two_lectures(rt)
    ids = [r["id"] for r in rt.db.query("SELECT id FROM chunks WHERE lecture_id = 'lec_os' ORDER BY rowid")]
    assert len(ids) >= 3
    a, b, c = ids[0], ids[1], ids[2]
    # Semantic ranking: a, b. Keyword ranking: c, b, a.
    monkeypatch.setattr(R, "semantic_search", lambda *args, **kwargs: [(a, 0.9), (b, 0.8)])
    monkeypatch.setattr(R, "keyword_search", lambda *args, **kwargs: [{"chunk_id": cid} for cid in (c, b, a)])
    hits = {h.chunk_id: h for h in hybrid_retrieve(rt, "anything", limit=10)}
    expected_a = 1 / (RRF_K + 1) + 1 / (RRF_K + 3)
    expected_b = 1 / (RRF_K + 2) + 1 / (RRF_K + 2)
    expected_c = 1 / (RRF_K + 1)
    assert abs(hits[a].score - expected_a) < 1e-12
    assert abs(hits[b].score - expected_b) < 1e-12
    assert abs(hits[c].score - expected_c) < 1e-12
    assert hits[a].match == "hybrid" and hits[b].match == "hybrid" and hits[c].match == "keyword"
    assert hits[c].similarity == 0.0
    # a has a first-place semantic vote and a third-place keyword vote; b is second on
    # both lists; c only appears once. The fused order is a > b > c.
    ordered = [h.chunk_id for h in sorted(hits.values(), key=lambda h: (h.score, h.similarity, h.keyword_rank or 999), reverse=True)]
    assert ordered == [a, b, c]
    assert hits[b].score > hits[c].score > 0


def test_hybrid_retrieval_per_lecture_cap(rt):
    seed_two_lectures(rt)
    hits = hybrid_retrieve(rt, "page memory window", limit=10, per_lecture_cap=1)
    counts: dict[str, int] = {}
    for h in hits:
        counts[h.lecture_id] = counts.get(h.lecture_id, 0) + 1
    assert counts.get("lec_os", 0) <= 1 and counts.get("lec_net", 0) <= 1


def test_hybrid_retrieval_blank_query_returns_nothing(rt):
    seed_two_lectures(rt)
    assert hybrid_retrieve(rt, "   ", limit=5) == []
    assert hybrid_retrieve(rt, "zzzqqqxyw", lecture_id="lec_os", limit=5) == []


def test_has_supporting_hits_uses_keyword_presence_or_similarity_threshold():
    class H:
        def __init__(self, sim, kw):
            self.similarity, self.keyword_rank = sim, kw

    assert has_supporting_hits([], 0.3) is False
    assert has_supporting_hits([H(0.1, None)], 0.3) is False
    assert has_supporting_hits([H(0.3, None)], 0.3) is True
    assert has_supporting_hits([H(0.0, 4)], 0.9) is True


def test_search_archive_filters_course_kind_date(rt):
    seed_two_lectures(rt)
    results, total = search_archive(rt, "page table window", filters={"course": "Computer Networks"}, limit=10)
    assert total == len(results) > 0
    assert all(r["course"] == "Computer Networks" for r in results)

    results, _ = search_archive(rt, "page fault rate", filters={"kind": "formula"}, limit=10)
    assert results and all(r["kind"] == "formula" for r in results)

    from datetime import timedelta

    recent = (utcnow() - timedelta(days=1)).strftime("%Y-%m-%d")
    results, _ = search_archive(rt, "window page memory", filters={"date_from": recent}, limit=10)
    assert results and all(r["lecture_id"] == "lec_os" for r in results)

    old_to = (utcnow() - timedelta(days=2)).strftime("%Y-%m-%d")
    results, _ = search_archive(rt, "window page memory", filters={"date_to": old_to}, limit=10)
    assert results and all(r["lecture_id"] == "lec_net" for r in results)


def test_search_result_shape(rt):
    seed_two_lectures(rt)
    results, _ = search_archive(rt, "Belady anomaly", limit=5)
    r = results[0]
    for key in ("chunk_id", "lecture_id", "lecture_title", "course", "kind", "timestamp_ms", "timestamp", "seconds", "text", "snippet", "score", "match"):
        assert key in r
    assert r["timestamp"].startswith("[")
    assert r["seconds"] == r["timestamp_ms"] / 1000


def test_delete_lecture_index_removes_fts_chunks_and_vectors(rt):
    seed_two_lectures(rt)
    before = rt.vectors.count()
    assert before > 0
    delete_lecture_index(rt, "lec_os")
    after = rt.vectors.count()
    assert after < before
    assert rt.db.query("SELECT id FROM chunks WHERE lecture_id = 'lec_os'") == []
    assert keyword_search(rt.db, "Belady anomaly", limit=5, lecture_id="lec_os") == []
    hits = hybrid_retrieve(rt, "Belady anomaly FIFO", limit=5)
    assert all(h.lecture_id != "lec_os" for h in hits)


def test_make_snippet_centres_on_first_match_and_adds_ellipses():
    text = "alpha " * 40 + "belady anomaly " + "omega " * 40
    snip = make_snippet(text, "Belady anomaly", width=80)
    assert "belady anomaly" in snip
    assert snip.startswith("…") and snip.endswith("…")
    short = "Short text."
    assert make_snippet(short, "short", width=80) == short


def test_sqlite_vector_store_fallback_roundtrip(rt):
    # rt uses the SQLite fallback via settings.vector_backend="sqlite"
    seed_two_lectures(rt)
    assert rt.vectors.name == "sqlite_fallback"
    assert rt.vectors.count() == int(rt.db.scalar("SELECT COUNT(*) FROM chunks") or 0)
    vec = rt.embeddings.embed_query("Belady anomaly more frames FIFO")
    pairs = rt.vectors.query(vec, top_k=3)
    assert len(pairs) == 3 and pairs[0][1] >= pairs[1][1] >= pairs[2][1]
    _ = Database  # silence unused import for linters
