from __future__ import annotations

import pytest

from app.services.citations import (
    REFUSAL_TEXT,
    make_context_block,
    refusal,
    strip_markers,
    validate_answer,
)
from app.services.textutil import derive_topic, meaningful_tokens


def block(ref: str, cid: str, text: str, start_ms: int, kind: str = "transcript", topic: str | None = None) -> dict:
    return make_context_block(
        ref,
        {
            "chunk_id": cid, "lecture_id": "lec1", "lecture_title": "Memory & Paging", "course": "OS",
            "start_ms": start_ms, "end_ms": start_ms + 5000, "kind": kind, "topic": topic, "text": text,
        },
    )


BLOCKS = [
    block("S1", "ch_a", "Paging divides memory into pages and frames.", 60000),
    block("S2", "ch_b", "EAT equals one minus p times memory plus p times fault.", 900000),
    block("S3", "ch_c", "FIFO can suffer Belady's anomaly.", 2100000, topic="Belady's anomaly"),
]


def test_refusal_constant_is_exact():
    assert REFUSAL_TEXT == "This wasn't covered in the lecture"
    r = refusal("What is the capital of France?")
    assert r.answered is False
    assert r.answer == "This wasn't covered in the lecture"
    assert r.sources == []


def test_valid_answer_keeps_only_supplied_chunks_and_derives_timestamps():
    raw = {
        "answerable": True,
        "answer": "Paging uses fixed-size pages and frames [[S1]].",
        "citations": [{"ref": "S1", "chunk_id": "ch_a", "quote": "fixed-size pages"}],
        "topic": "Paging",
    }
    result = validate_answer(raw, BLOCKS, "What is paging?")
    assert result.answered is True
    assert result.answer == "Paging uses fixed-size pages and frames."
    assert "[[S1]]" not in result.answer
    assert len(result.sources) == 1
    src = result.sources[0]
    assert src.chunk_id == "ch_a"
    assert src.timestamp_ms == 60000
    assert src.timestamp == "[01:00]"
    assert src.seconds == 60.0
    assert src.lecture_title == "Memory & Paging"
    assert src.course == "OS"
    assert src.quote == "fixed-size pages"
    assert result.topic == "Paging"


def test_invented_timestamps_in_answer_are_not_trusted_metadata():
    raw = {
        "answerable": True,
        "answer": "Paging divides memory [[S1]] (the model claims [99:59]).",
        "citations": [{"chunk_id": "ch_a", "timestamp_ms": 999999}],
        "topic": "Paging",
    }
    result = validate_answer(raw, BLOCKS, "paging?")
    assert result.sources[0].timestamp_ms == 60000  # from the stored block, not the model


def test_unknown_chunk_id_is_rejected():
    raw = {
        "answerable": True,
        "answer": "Made up fact.",
        "citations": [{"chunk_id": "ch_does_not_exist", "ref": "S9"}],
        "topic": "Paging",
    }
    result = validate_answer(raw, BLOCKS, "anything?")
    assert result.answered is False
    assert result.answer == REFUSAL_TEXT
    assert result.sources == []


def test_answerable_without_any_citation_becomes_refusal():
    raw = {"answerable": True, "answer": "Paging is great.", "citations": [], "topic": "Paging"}
    result = validate_answer(raw, BLOCKS, "paging?")
    assert result.answered is False
    assert result.answer == REFUSAL_TEXT


def test_answerable_false_is_refusal_even_with_markers():
    raw = {"answerable": False, "answer": "Maybe [[S1]]", "citations": [{"chunk_id": "ch_a"}]}
    result = validate_answer(raw, BLOCKS, "q")
    assert result.answered is False
    assert result.answer == REFUSAL_TEXT


def test_empty_answer_is_refusal():
    assert validate_answer({"answerable": True, "answer": "   ", "citations": [{"chunk_id": "ch_a"}]}, BLOCKS, "q").answered is False
    assert validate_answer({"answerable": True, "answer": "x", "citations": [{"chunk_id": "ch_a"}]}, [], "q").answered is False
    assert validate_answer(None, BLOCKS, "q").answered is False


def test_inline_markers_alone_are_accepted_when_they_refer_to_supplied_blocks():
    raw = {"answerable": True, "answer": "FIFO has Belady's anomaly [[S3]].", "citations": [], "topic": "Belady's anomaly"}
    result = validate_answer(raw, BLOCKS, "Belady?")
    assert result.answered is True
    assert [s.chunk_id for s in result.sources] == ["ch_c"]


def test_citation_by_ref_only_is_accepted_and_deduplicated():
    raw = {
        "answerable": True,
        "answer": "One [[S1]] two [[S1]] three.",
        "citations": [{"ref": "S1"}, {"chunk_id": "ch_b"}, {"ref": "s1"}],
        "topic": "Both",
    }
    result = validate_answer(raw, BLOCKS, "q")
    assert [s.chunk_id for s in result.sources] == ["ch_a", "ch_b"]
    assert result.sources[0].ref == "S1"
    assert result.sources[1].ref == "S2"
    assert result.answer == "One two three."


def test_non_dict_citations_and_bad_entries_are_ignored():
    raw = {
        "answerable": True,
        "answer": "Grounded [[S2]]",
        "citations": [None, 42, "S2", {"chunk_id": "nope"}, {"ref": "S77"}],
        "topic": None,
    }
    result = validate_answer(raw, BLOCKS, "What is EAT?")
    assert result.answered is True
    assert [s.chunk_id for s in result.sources] == ["ch_b"]
    assert result.topic  # falls back to a derived topic


def test_topic_is_sanitised_and_bounded():
    raw = {"answerable": True, "answer": "x [[S1]]", "citations": [{"chunk_id": "ch_a"}], "topic": "  " + "a" * 100}
    result = validate_answer(raw, BLOCKS, "What is paging?")
    assert len(result.topic) <= 48
    assert result.topic == "Paging"


def test_quote_is_normalised_and_truncated():
    raw = {"answerable": True, "answer": "x [[S1]]", "citations": [{"chunk_id": "ch_a", "quote": "  " + "q" * 500}]}
    result = validate_answer(raw, BLOCKS, "q")
    assert result.sources[0].quote is not None
    assert len(result.sources[0].quote) <= 280
    assert not result.sources[0].quote.startswith(" ")


def test_strip_markers():
    assert strip_markers("Hello [[S1]] world [[S2]].") == "Hello  world ."
    assert strip_markers("") == ""


def test_make_context_block_parses_formula_chunks():
    b = make_context_block(
        "S1",
        {
            "id": "ch_f", "lecture_id": "lec1", "lecture_title": "T", "course": "C", "start_ms": 1000,
            "kind": "formula", "topic": "Effective Access Time (EAT)",
            "text": "Effective Access Time (EAT)\nAverage time per access.\nLaTeX: \\mathrm{EAT} = (1-p)t_{mem} + p t_{fault}",
        },
    )
    assert b["title"] == "Effective Access Time (EAT)"
    assert b["latex"] == r"\mathrm{EAT} = (1-p)t_{mem} + p t_{fault}"
    assert b["description"] == "Average time per access."
    assert b["topic"] == "Effective Access Time (EAT)"


def test_make_context_block_tolerates_flattened_formula_text():
    b = make_context_block(
        "S1",
        {
            "chunk_id": "ch_f", "lecture_id": "lec1", "kind": "formula", "topic": "PA",
            "start_ms": 5, "text": "PA = f × S + d Description here. LaTeX: \\mathrm{PA} = f \\times S + d",
        },
    )
    assert b["latex"] == r"\mathrm{PA} = f \times S + d"
    assert "Description here." in b["description"]


@pytest.mark.parametrize(
    "question,expected",
    [
        ("What is the capital of France?", "Capital France"),
        ("Explain the TLB", "TLB"),
        ("What is Belady's anomaly?", "Belady's Anomaly"),
        ("Why does FIFO fail?", "FIFO Fail"),
        ("", "General"),
        ("what is it?", "General"),
    ],
)
def test_derive_topic(question, expected):
    assert derive_topic(question) == expected


def test_meaningful_tokens_drops_stopwords_and_keeps_technical_terms():
    toks = meaningful_tokens("What is the TLB and why does EAT matter in 4 KB pages?")
    assert "tlb" in toks and "eat" in toks and "kb" in toks
    assert "the" not in toks and "is" not in toks
