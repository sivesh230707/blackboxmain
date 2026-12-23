from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..utils import fmt_timestamp, normalize_ws
from .textutil import derive_topic

REFUSAL_TEXT = "This wasn't covered in the lecture"

_MARKER_RE = re.compile(r"\[\[?\s*S(\d+)\s*\]?\]", re.IGNORECASE)


@dataclass
class CitationSource:
    ref: str
    chunk_id: str
    lecture_id: str
    lecture_title: str
    course: str
    timestamp_ms: int
    timestamp: str
    kind: str
    quote: str | None = None
    seconds: float = 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "ref": self.ref,
            "chunk_id": self.chunk_id,
            "lecture_id": self.lecture_id,
            "lecture_title": self.lecture_title,
            "course": self.course,
            "timestamp_ms": self.timestamp_ms,
            "timestamp": self.timestamp,
            "kind": self.kind,
            "quote": self.quote,
            "seconds": self.seconds,
        }


@dataclass
class ValidatedAnswer:
    answered: bool
    answer: str
    sources: list[CitationSource] = field(default_factory=list)
    topic: str = "General"


def make_context_block(ref: str, chunk: dict[str, Any]) -> dict[str, Any]:
    start_ms = int(chunk.get("start_ms") or chunk.get("offset_ms") or 0)
    kind = chunk.get("kind") or "transcript"
    raw_text = str(chunk.get("text") or "")
    title = normalize_ws(chunk.get("topic") or "")
    latex = ""
    description = ""
    if kind == "formula":
        # Formula chunks are stored as "Title\ndescription\nLaTeX: ..."; parse the
        # structure before flattening so extractive providers can quote the formula.
        lines = [normalize_ws(ln) for ln in raw_text.splitlines() if ln.strip()]
        if len(lines) >= 2:
            title = title or lines[0]
            latex_parts = [ln[len("LaTeX:") :].strip() for ln in lines if ln.startswith("LaTeX:")]
            latex = latex_parts[0] if latex_parts else ""
            description = " ".join(ln for ln in lines[1:] if not ln.startswith("LaTeX:")).strip()
        else:
            # Flat text (legacy chunks): strip the title and trailing LaTeX marker.
            flat = normalize_ws(raw_text)
            if title and flat.startswith(title):
                flat = flat[len(title) :].strip()
            idx = flat.find("LaTeX:")
            if idx >= 0:
                latex = flat[idx + len("LaTeX:") :].strip()
                description = flat[:idx].strip()
            else:
                description = flat
            if not title:
                title = lines[0] if lines else ""
    return {
        "ref": ref,
        "chunk_id": chunk["chunk_id"] if "chunk_id" in chunk else chunk["id"],
        "lecture_id": chunk["lecture_id"],
        "lecture_title": chunk.get("lecture_title") or chunk.get("title") or "Lecture",
        "course": chunk.get("course") or "",
        "start_ms": start_ms,
        "end_ms": int(chunk.get("end_ms") or start_ms),
        "kind": kind,
        "topic": chunk.get("topic") or (title if kind == "formula" else None),
        "title": title,
        "description": description,
        "latex": latex,
        "text": normalize_ws(raw_text),
    }


def source_from_block(block: dict[str, Any], quote: str | None = None) -> CitationSource:
    start_ms = int(block.get("start_ms") or 0)
    return CitationSource(
        ref=str(block.get("ref") or ""),
        chunk_id=block["chunk_id"],
        lecture_id=block["lecture_id"],
        lecture_title=block.get("lecture_title") or "Lecture",
        course=block.get("course") or "",
        timestamp_ms=start_ms,
        timestamp=fmt_timestamp(start_ms),
        kind=block.get("kind") or "transcript",
        quote=(normalize_ws(quote)[:280] if quote else None),
        seconds=round(start_ms / 1000.0, 2),
    )


def refusal(question: str) -> ValidatedAnswer:
    return ValidatedAnswer(
        answered=False,
        answer=REFUSAL_TEXT,
        sources=[],
        topic="Outside lecture scope",
    )


def _clean_topic(value: Any, question: str) -> str:
    if isinstance(value, str):
        t = normalize_ws(value).strip(" .,:;#-")
        t = re.sub(r"\s+", " ", t)
        if 2 <= len(t) <= 48:
            return t
    return derive_topic(question)


def validate_answer(raw: Any, blocks: list[dict[str, Any]], question: str) -> ValidatedAnswer:
    """Validate a provider's structured answer against retrieved context blocks.

    Security/integrity rules:
    - timestamps and lecture metadata come from stored blocks, never from model output;
    - a citation is accepted only if its chunk id is one of the supplied blocks;
    - an "answerable" result with no valid citation becomes the exact refusal;
    - ``[[S1]]`` markers are removed from the visible answer (sources render as chips).
    """
    if not blocks or not isinstance(raw, dict):
        return refusal(question)
    if raw.get("answerable") is False:
        return refusal(question)
    answer = str(raw.get("answer") or "").strip()
    if not answer:
        return refusal(question)

    by_chunk = {b["chunk_id"]: b for b in blocks}
    by_ref = {str(b.get("ref", "")).upper(): b for b in blocks}

    citations = raw.get("citations")
    if not isinstance(citations, list):
        citations = []

    selected: list[tuple[dict[str, Any], str | None]] = []
    seen: set[str] = set()

    def add(block: dict[str, Any], quote: str | None = None) -> None:
        cid = block["chunk_id"]
        if cid in seen:
            return
        seen.add(cid)
        selected.append((block, quote if isinstance(quote, str) else None))

    for c in citations:
        if isinstance(c, str):
            ref = c.strip().upper()
            if ref in by_ref:
                add(by_ref[ref])
            elif c.strip() in by_chunk:
                add(by_chunk[c.strip()])
            continue
        if not isinstance(c, dict):
            continue
        cid = str(c.get("chunk_id") or "").strip()
        ref = str(c.get("ref") or "").strip().upper()
        quote = c.get("quote") if isinstance(c.get("quote"), str) else None
        if cid and cid in by_chunk:
            add(by_chunk[cid], quote)
        elif ref and ref in by_ref:
            add(by_ref[ref], quote)

    # Also accept inline [[S1]] markers as long as they refer to supplied blocks.
    for m in _MARKER_RE.finditer(answer):
        b = by_ref.get(f"S{m.group(1)}")
        if b:
            add(b)

    if not selected:
        return refusal(question)

    clean_answer = _MARKER_RE.sub("", answer)
    clean_answer = re.sub(r"[ \t]+([.,;:!?])", r"\1", clean_answer)
    clean_answer = re.sub(r"[ \t]{2,}", " ", clean_answer).strip()
    if not clean_answer:
        return refusal(question)

    sources = [source_from_block(b, quote) for b, quote in selected]
    topic = _clean_topic(raw.get("topic"), question)
    return ValidatedAnswer(answered=True, answer=clean_answer, sources=sources, topic=topic)


def strip_markers(text: str) -> str:
    return _MARKER_RE.sub("", text or "").strip()
