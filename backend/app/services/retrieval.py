from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from ..utils import fmt_timestamp, normalize_ws
from .textutil import meaningful_tokens

logger = logging.getLogger("blackbox.retrieval")

RRF_K = 60


@dataclass
class RetrievedChunk:
    chunk_id: str
    lecture_id: str
    lecture_title: str
    course: str
    lecture_started_at: str
    kind: str
    text: str
    start_ms: int
    end_ms: int
    topic: str | None
    similarity: float = 0.0
    keyword_rank: int | None = None
    score: float = 0.0
    match: str = "semantic"

    @property
    def timestamp(self) -> str:
        return fmt_timestamp(self.start_ms)

    @property
    def seconds(self) -> float:
        return round(self.start_ms / 1000.0, 2)

    @property
    def supported(self) -> bool:
        return self.keyword_rank is not None or self.similarity > 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "lecture_id": self.lecture_id,
            "lecture_title": self.lecture_title,
            "course": self.course,
            "start_ms": self.start_ms,
            "end_ms": self.end_ms,
            "kind": self.kind,
            "text": self.text,
            "topic": self.topic,
        }


def _escape_fts_token(tok: str) -> str:
    return '"' + tok.replace('"', '""') + '"'


def _filter_sql(
    filters: dict[str, Any] | None,
    lecture_id: str | None,
    alias_c: str = "c",
    alias_l: str = "l",
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if lecture_id:
        clauses.append(f"{alias_c}.lecture_id = ?")
        params.append(lecture_id)
    f = filters or {}
    course = f.get("course") or f.get("courses")
    if course:
        if isinstance(course, (list, tuple, set)):
            vals = [c for c in course if c]
            if vals:
                clauses.append(f"{alias_l}.course IN ({','.join('?' for _ in vals)})")
                params.extend(vals)
        else:
            clauses.append(f"{alias_l}.course = ?")
            params.append(course)
    date_from = f.get("date_from") or f.get("from")
    date_to = f.get("date_to") or f.get("to")
    if date_from:
        clauses.append(f"substr({alias_l}.started_at, 1, 10) >= ?")
        params.append(str(date_from)[:10])
    if date_to:
        clauses.append(f"substr({alias_l}.started_at, 1, 10) <= ?")
        params.append(str(date_to)[:10])
    kind = f.get("kind") or f.get("type")
    if kind:
        kinds = [kind] if isinstance(kind, str) else list(kind)
        if kinds:
            clauses.append(f"{alias_c}.kind IN ({','.join('?' for _ in kinds)})")
            params.extend(kinds)
    return (" AND ".join(clauses), params)


def _chunk_row_select() -> str:
    return (
        "SELECT c.id AS chunk_id, c.lecture_id, c.kind, c.text, c.start_ms, c.end_ms, c.topic, "
        "c.source_id, c.metadata_json, l.title AS lecture_title, l.course, "
        "l.started_at AS lecture_started_at "
        "FROM chunks c JOIN lectures l ON l.id = c.lecture_id "
    )


def _row_to_retrieved(row: dict[str, Any]) -> RetrievedChunk:
    return RetrievedChunk(
        chunk_id=row["chunk_id"],
        lecture_id=row["lecture_id"],
        lecture_title=row.get("lecture_title") or "Lecture",
        course=row.get("course") or "",
        lecture_started_at=row.get("lecture_started_at") or "",
        kind=row["kind"],
        text=row["text"],
        start_ms=int(row.get("start_ms") or 0),
        end_ms=int(row.get("end_ms") or 0),
        topic=row.get("topic"),
    )


def keyword_search(
    db,
    query: str,
    *,
    limit: int = 20,
    lecture_id: str | None = None,
    filters: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """FTS5 keyword search with timestamp/lecture filters. Returns rows best-first."""
    tokens = list(dict.fromkeys(meaningful_tokens(query)))
    if not tokens:
        return []
    where, params = _filter_sql(filters, lecture_id)
    like_lower = "%" + query.strip().lower() + "%"
    if db.has_fts:
        match = " OR ".join(_escape_fts_token(t) for t in tokens)
        sql = (
            _chunk_row_select()
            + "JOIN chunks_fts f ON f.chunk_id = c.id "
            "WHERE chunks_fts MATCH ?"
            + (f" AND {where}" if where else "")
            + " ORDER BY bm25(chunks_fts) ASC LIMIT ?"
        )
        try:
            return db.query(sql, [match, *params, int(limit)])
        except Exception as exc:
            logger.warning("FTS query failed (%s); trying fallback LIKE search", exc)
    # Fallback: every token must appear? Use OR across tokens, rank by number of hits.
    like_clauses = " OR ".join("lower(c.text) LIKE ?" for _ in tokens)
    like_params = [f"%{t}%" for t in tokens]
    sql = (
        _chunk_row_select()
        + f"WHERE ({like_clauses})"
        + (f" AND {where}" if where else "")
        + " LIMIT ?"
    )
    rows = db.query(sql, [*like_params, *params, int(limit) * 3])
    scored = []
    for r in rows:
        low = r["text"].lower()
        hits = sum(1 for t in tokens if t in low) + (0.5 if query.lower() in low else 0)
        scored.append((hits, r))
    scored.sort(key=lambda x: x[0], reverse=True)
    # If phrase/tokens are absent except loose matches, still return top rows (fallback only).
    _ = like_lower
    return [r for _, r in scored[:limit]]


def semantic_search(
    embeddings,
    vectors,
    query: str,
    *,
    candidate_k: int = 40,
    lecture_id: str | None = None,
) -> list[tuple[str, float]]:
    try:
        vec = embeddings.embed_query(query)
    except Exception as exc:
        logger.warning("Query embedding failed: %s", exc)
        return []
    return vectors.query(vec, top_k=candidate_k, lecture_id=lecture_id)


def hybrid_retrieve(
    rt,
    query: str,
    *,
    lecture_id: str | None = None,
    filters: dict[str, Any] | None = None,
    limit: int = 8,
    candidate_k: int = 40,
    per_lecture_cap: int | None = None,
    min_semantic_similarity: float | None = None,
) -> list[RetrievedChunk]:
    """Semantic + keyword retrieval fused with Reciprocal Rank Fusion."""
    query = (query or "").strip()
    if not query:
        return []
    db = rt.db
    where, params = _filter_sql(filters, lecture_id)
    allowed: dict[str, dict[str, Any]] = {}
    if where:
        rows = db.query(
            _chunk_row_select() + f"WHERE {where}", params
        )
        allowed = {r["chunk_id"]: r for r in rows}

    sem_pairs = semantic_search(
        rt.embeddings, rt.vectors, query, candidate_k=max(candidate_k, 40) * (2 if where else 1), lecture_id=lecture_id
    )
    # Nearest-neighbour search always returns *something*; drop semantic-only
    # candidates that are effectively unrelated to the query so a nonsense search
    # does not surface random chunks. Keyword matches are kept regardless.
    floor = min_semantic_similarity if min_semantic_similarity is not None else rt.embeddings.min_similarity
    sem_pairs = [(cid, sim) for cid, sim in sem_pairs if float(sim) >= floor]
    if where:
        sem_pairs = [(cid, sim) for cid, sim in sem_pairs if cid in allowed]
    sem_pairs = sem_pairs[:candidate_k]

    kw_rows = keyword_search(db, query, limit=candidate_k, lecture_id=lecture_id, filters=filters)
    kw_rank = {r["chunk_id"]: i + 1 for i, r in enumerate(kw_rows)}

    # Load chunk rows for every candidate in one query.
    candidate_ids = list({cid for cid, _ in sem_pairs} | set(kw_rank))
    if not candidate_ids:
        return []
    rows: dict[str, dict[str, Any]] = dict(allowed) if where else {}
    missing = [cid for cid in candidate_ids if cid not in rows]
    if missing:
        placeholders = ",".join("?" for _ in missing)
        for r in db.query(_chunk_row_select() + f"WHERE c.id IN ({placeholders})", missing):
            rows[r["chunk_id"]] = r
    for r in kw_rows:
        rows.setdefault(r["chunk_id"], r)

    sem_rank = {cid: i + 1 for i, (cid, _) in enumerate(sem_pairs)}
    sem_sim = dict(sem_pairs)

    merged: list[RetrievedChunk] = []
    for cid in candidate_ids:
        row = rows.get(cid)
        if not row:
            continue
        rc = _row_to_retrieved(row)
        rc.similarity = float(sem_sim.get(cid, 0.0))
        rc.keyword_rank = kw_rank.get(cid)
        score = 0.0
        if cid in sem_rank:
            score += 1.0 / (RRF_K + sem_rank[cid])
        if rc.keyword_rank is not None:
            score += 1.0 / (RRF_K + rc.keyword_rank)
        rc.score = score
        if cid in sem_rank and rc.keyword_rank is not None:
            rc.match = "hybrid"
        elif rc.keyword_rank is not None:
            rc.match = "keyword"
        else:
            rc.match = "semantic"
        merged.append(rc)

    merged.sort(key=lambda r: (r.score, r.similarity, r.keyword_rank or 999), reverse=True)
    if per_lecture_cap:
        counts: dict[str, int] = {}
        capped: list[RetrievedChunk] = []
        for rc in merged:
            if counts.get(rc.lecture_id, 0) >= per_lecture_cap:
                continue
            counts[rc.lecture_id] = counts.get(rc.lecture_id, 0) + 1
            capped.append(rc)
        merged = capped
    return merged[:limit]


def has_supporting_hits(hits: list[RetrievedChunk], min_similarity: float) -> bool:
    """True when at least one retrieved chunk is relevant enough to ground an answer.

    Semantic-only hits must clear the similarity threshold. Keyword hits count only when
    they match at least one meaningful query token (stopwords are excluded upstream).
    """
    return any(h.keyword_rank is not None or h.similarity >= min_similarity for h in hits)


def make_snippet(text: str, query: str, width: int = 220) -> str:
    clean = normalize_ws(text)
    if len(clean) <= width:
        return clean
    lower = clean.lower()
    pos = -1
    for tok in meaningful_tokens(query):
        pos = lower.find(tok)
        if pos >= 0:
            break
    if pos < 0:
        pos = 0
    start = max(0, pos - width // 3)
    end = min(len(clean), start + width)
    start = max(0, end - width)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(clean) else ""
    return prefix + clean[start:end].strip() + suffix


def search_archive(
    rt,
    query: str,
    *,
    filters: dict[str, Any] | None = None,
    limit: int = 30,
) -> tuple[list[dict[str, Any]], int]:
    t0 = time.perf_counter()
    hits = hybrid_retrieve(rt, query, filters=filters, limit=limit, candidate_k=60)
    results = []
    for h in hits:
        results.append(
            {
                "chunk_id": h.chunk_id,
                "lecture_id": h.lecture_id,
                "lecture_title": h.lecture_title,
                "course": h.course,
                "kind": h.kind,
                "timestamp_ms": h.start_ms,
                "timestamp": h.timestamp,
                "seconds": h.seconds,
                "text": h.text,
                "snippet": make_snippet(h.text, query),
                "score": round(h.score, 6),
                "match": h.match,
            }
        )
    _ = t0
    return results, len(results)
