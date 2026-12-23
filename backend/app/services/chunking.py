from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..utils import content_hash, normalize_ws


@dataclass
class ChunkDraft:
    kind: str  # transcript | formula | board
    text: str
    start_ms: int
    end_ms: int
    source_id: str | None = None
    topic: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


def chunk_transcript(
    segments: list[dict[str, Any]],
    *,
    max_chars: int = 420,
    overlap_segments: int = 1,
) -> list[ChunkDraft]:
    """Group timestamped transcript segments into overlapping, size-bounded chunks.

    Overlap only carries whole trailing segments, so the first/last timestamps of a
    chunk always correspond to real speech boundaries. A single over-long segment is
    kept intact rather than truncated.
    """
    clean = [
        {
            "start_ms": int(s["start_ms"]),
            "end_ms": int(s["end_ms"]),
            "text": normalize_ws(str(s.get("text", ""))),
            "id": s.get("id"),
            "capture_id": s.get("capture_id"),
        }
        for s in segments
        if normalize_ws(str(s.get("text", "")))
    ]
    clean.sort(key=lambda s: (s["start_ms"], s["end_ms"]))
    if not clean:
        return []

    chunks: list[ChunkDraft] = []
    i = 0
    n = len(clean)
    overlap = max(0, int(overlap_segments))
    while i < n:
        chosen: list[dict[str, Any]] = []
        size = 0
        j = i
        while j < n:
            t = clean[j]["text"]
            added = len(t) + (1 if chosen else 0)
            if chosen and size + added > max_chars:
                break
            chosen.append(clean[j])
            size += added
            j += 1
        text = " ".join(c["text"] for c in chosen)
        chunks.append(
            ChunkDraft(
                kind="transcript",
                text=text,
                start_ms=chosen[0]["start_ms"],
                end_ms=chosen[-1]["end_ms"],
                source_id=chosen[0]["id"],
                metadata={
                    "segment_ids": [c["id"] for c in chosen if c.get("id")],
                    "capture_ids": sorted({c["capture_id"] for c in chosen if c.get("capture_id")}),
                },
            )
        )
        if j >= n:
            break
        step_back = overlap if len(chosen) > overlap else 0
        next_i = j - step_back
        # Safety: always make forward progress.
        i = next_i if next_i > i else j
    return chunks


def board_item_to_chunk(item: dict[str, Any]) -> ChunkDraft | None:
    """Turn a persisted board item into an indexable chunk. Formulas get kind=formula."""
    kind = item.get("kind")
    title = normalize_ws(item.get("title") or "")
    latex = (item.get("latex") or "").strip()
    description = normalize_ws(item.get("description") or "")
    if kind == "formula":
        if not latex:
            return None
        parts = [p for p in (title, description, f"LaTeX: {latex}") if p]
        chunk_kind = "formula"
    elif kind == "diagram":
        parts = [p for p in (title, description) if p]
        chunk_kind = "board"
    else:
        text = normalize_ws(item.get("source_text") or "")
        parts = [p for p in (title, description, text) if p]
        chunk_kind = "board"
    text = "\n".join(parts)
    if not text.strip():
        return None
    return ChunkDraft(
        kind=chunk_kind,
        text=text,
        start_ms=int(item.get("offset_ms") or 0),
        end_ms=int(item.get("offset_ms") or 0) + 1000,
        source_id=item.get("id"),
        topic=title or None,
        metadata={"board_kind": kind, "capture_id": item.get("capture_id")},
    )


def chunk_fingerprint(chunk: ChunkDraft) -> str:
    return content_hash(chunk.kind, chunk.text, str(chunk.start_ms))
