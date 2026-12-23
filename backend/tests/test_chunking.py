from __future__ import annotations

from app.services.chunking import board_item_to_chunk, chunk_fingerprint, chunk_transcript


def seg(i: int, text: str, step: int = 5000) -> dict:
    return {"id": f"s{i}", "capture_id": "c1", "start_ms": i * step, "end_ms": i * step + step - 500, "text": text}


def test_empty_input_returns_no_chunks():
    assert chunk_transcript([]) == []
    assert chunk_transcript([{"start_ms": 0, "end_ms": 100, "text": "   "}]) == []


def test_chunks_respect_size_bound_and_keep_whole_segments():
    segments = [seg(i, f"Sentence number {i} " + "x" * 60) for i in range(12)]
    chunks = chunk_transcript(segments, max_chars=220, overlap_segments=1)
    assert len(chunks) > 2
    for ch in chunks:
        assert ch.kind == "transcript"
        assert len(ch.text) <= 260  # only one over-long segment could exceed the soft bound
        assert ch.text.startswith("Sentence number")
        assert ch.end_ms > ch.start_ms


def test_overlap_repeats_one_trailing_segment():
    segments = [seg(0, "alpha " * 10), seg(1, "beta " * 10), seg(2, "gamma " * 10), seg(3, "delta " * 10)]
    chunks = chunk_transcript(segments, max_chars=130, overlap_segments=1)
    assert len(chunks) >= 2
    first_words = {s for s in ("alpha", "beta", "gamma", "delta") if s in chunks[0].text}
    second_words = {s for s in ("alpha", "beta", "gamma", "delta") if s in chunks[1].text}
    assert first_words & second_words, "consecutive chunks should share exactly the overlapping trailing segment"


def test_timestamps_follow_segment_boundaries():
    segments = [seg(0, "one " * 30), seg(3, "two " * 30), seg(7, "three " * 30)]
    chunks = chunk_transcript(segments, max_chars=100, overlap_segments=0)
    starts = [c.start_ms for c in chunks]
    assert starts == sorted(starts)
    # Each chunk starts on a real segment start and ends on a real segment end.
    valid_starts = {s["start_ms"] for s in segments}
    valid_ends = {s["end_ms"] for s in segments}
    for ch in chunks:
        assert ch.start_ms in valid_starts
        assert ch.end_ms in valid_ends
        assert ch.end_ms > ch.start_ms


def test_single_overlong_segment_is_not_truncated_and_progress_is_made():
    long_text = "word " * 400
    segments = [seg(0, long_text.strip()), seg(1, "short tail")]
    chunks = chunk_transcript(segments, max_chars=50, overlap_segments=2)
    assert len(chunks) == 2
    assert chunks[0].text == long_text.strip()
    assert "short tail" in chunks[1].text


def test_no_overlap_produces_partition():
    segments = [seg(i, f"part{i} " * 8) for i in range(6)]
    chunks = chunk_transcript(segments, max_chars=70, overlap_segments=0)
    joined = " ".join(c.text for c in chunks)
    for i in range(6):
        assert joined.count(f"part{i}") == 8


def test_unsorted_segments_are_sorted():
    segments = [seg(2, "late words here"), seg(0, "early words here")]
    chunks = chunk_transcript(segments, max_chars=500)
    assert len(chunks) == 1
    assert chunks[0].text.startswith("early words here")
    assert chunks[0].start_ms == 0


def test_out_of_order_input_timestamps_sorted():
    a = {"id": "a", "start_ms": 9000, "end_ms": 9500, "text": "later"}
    b = {"id": "b", "start_ms": 1000, "end_ms": 1500, "text": "earlier"}
    chunks = chunk_transcript([a, b], max_chars=10)
    assert [c.start_ms for c in chunks] == [1000, 9000]


def test_board_item_formula_becomes_formula_chunk():
    item = {
        "id": "bd1", "kind": "formula", "title": "EAT",
        "latex": r"\mathrm{EAT} = (1-p)t_{mem} + p t_{fault}",
        "description": "Effective access time.", "offset_ms": 123000,
    }
    draft = board_item_to_chunk(item)
    assert draft is not None
    assert draft.kind == "formula"
    assert draft.start_ms == 123000 and draft.end_ms == 124000
    assert "LaTeX: \\mathrm{EAT}" in draft.text
    assert "Effective access time." in draft.text


def test_board_item_diagram_and_text_become_board_chunks():
    diagram = {"id": "d1", "kind": "diagram", "title": "Translation", "description": "Arrows map pages to frames.", "offset_ms": 0}
    text = {"id": "t1", "kind": "text", "title": "Note", "description": "", "source_text": "offset stays unchanged", "offset_ms": 500}
    d = board_item_to_chunk(diagram)
    t = board_item_to_chunk(text)
    assert d is not None and d.kind == "board" and "Arrows map pages" in d.text
    assert t is not None and t.kind == "board" and "offset stays unchanged" in t.text


def test_formula_without_latex_is_skipped():
    item = {"id": "x", "kind": "formula", "title": "Empty", "latex": "", "description": "d", "offset_ms": 0}
    assert board_item_to_chunk(item) is None


def test_chunk_fingerprint_is_stable_and_sensitive_to_content():
    a = board_item_to_chunk({"id": "1", "kind": "text", "title": "T", "description": "same", "offset_ms": 1000})
    b = board_item_to_chunk({"id": "2", "kind": "text", "title": "T", "description": "same", "offset_ms": 1000})
    c = board_item_to_chunk({"id": "3", "kind": "text", "title": "T", "description": "different", "offset_ms": 1000})
    assert chunk_fingerprint(a) == chunk_fingerprint(b)
    assert chunk_fingerprint(a) != chunk_fingerprint(c)
