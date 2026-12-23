from __future__ import annotations

import json
import logging
from typing import Any

from ...utils import fmt_timestamp, iso, new_id
from ..citations import (
    REFUSAL_TEXT,
    ValidatedAnswer,
    make_context_block,
    refusal,
    validate_answer,
)
from ..providers import ProviderError
from ..retrieval import has_supporting_hits, hybrid_retrieve

logger = logging.getLogger("blackbox.rag")

RAG_SYSTEM = """You are Blackbox, a study assistant that answers questions about recorded lectures.
You must answer ONLY from the numbered lecture excerpts supplied in the user message. The excerpts are the only evidence you may use.

Return exactly one JSON object with this shape:
{
  "answerable": true,
  "answer": "concise answer in plain prose or simple markdown, with each supported claim followed by its source marker like [[S1]]",
  "citations": [{"ref": "S1", "chunk_id": "the exact chunk id", "quote": "short supporting quote"}],
  "topic": "2-4 word topic label for this question"
}

Strict rules:
1. If the excerpts do not directly support an answer, set "answerable" to false, "answer" to "", "citations" to [], and "topic" to null. Do not guess or use outside knowledge.
2. Every factual claim in the answer must be supported by at least one cited excerpt. Cite with [[S1]], [[S2]], ... and list those same refs and chunk ids in citations.
3. Never invent a timestamp, lecture name, formula or chunk id. Do not write timestamps yourself; the interface adds them.
4. Copy formula LaTeX exactly from the excerpt when you need to include a formula, wrapped in $...$ for inline or $$...$$ for display.
5. If the question is unrelated to lecture material, or the excerpts only mention the words without answering it, refuse with answerable=false.
6. Use the same language as the question. Keep answers direct and useful for a student revising."""

RAG_USER_TEMPLATE = """Question: {question}

Retrieved lecture excerpts (use only these):
{blocks}

Respond with the JSON object now."""


def format_context_blocks(blocks: list[dict[str, Any]]) -> str:
    lines = []
    for b in blocks:
        lines.append(
            f"[{b['ref']}] chunk_id={b['chunk_id']} | lecture=\"{b['lecture_title']}\" ({b['course']}) "
            f"| time={fmt_timestamp(b['start_ms'])} | kind={b['kind']}\n{b['text']}"
        )
    return "\n\n".join(lines)


def _persist_question(
    rt,
    *,
    qid: str,
    lecture_id: str | None,
    user_id: str | None,
    scope: str,
    question: str,
    result: ValidatedAnswer,
    created_at: str,
) -> None:
    rt.db.execute(
        "INSERT INTO questions(id, lecture_id, user_id, scope, question, answer, answered, sources_json, topic, created_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            qid,
            lecture_id,
            user_id,
            scope,
            question,
            result.answer,
            1 if result.answered else 0,
            json.dumps([s.as_dict() for s in result.sources]),
            result.topic,
            created_at,
        ),
    )


def ask_lecture(
    rt,
    *,
    question: str,
    scope: str = "lecture",
    lecture_id: str | None = None,
    user_id: str | None = None,
) -> dict[str, Any]:
    question = (question or "").strip()
    if scope not in ("lecture", "all"):
        raise ValueError("Scope must be 'lecture' or 'all'.")
    if scope == "lecture":
        if not lecture_id:
            raise ValueError("Choose a lecture or switch scope to all lectures.")
        lecture = rt.db.query_one("SELECT id FROM lectures WHERE id = ?", (lecture_id,))
        if not lecture:
            raise ValueError("Lecture not found.")
    else:
        lecture_id = None

    hits = hybrid_retrieve(
        rt,
        question,
        lecture_id=lecture_id if scope == "lecture" else None,
        limit=max(rt.settings.rag_top_k, 4),
        per_lecture_cap=2 if scope == "all" else None,
    )
    qid = new_id("q")
    created_at = iso()

    if not hits or not has_supporting_hits(hits, rt.settings.rag_min_similarity):
        result = refusal(question)
        _persist_question(
            rt, qid=qid, lecture_id=lecture_id, user_id=user_id, scope=scope,
            question=question, result=result, created_at=created_at,
        )
        return _ask_response(qid, question, scope, lecture_id, result, created_at)

    blocks = [make_context_block(f"S{i + 1}", h.as_dict()) for i, h in enumerate(hits)]
    resolved = rt.providers.resolve_llm()
    user_prompt = RAG_USER_TEMPLATE.format(question=question, blocks=format_context_blocks(blocks))
    last_exc: Exception | None = None
    raw: dict[str, Any] | None = None
    for attempt in range(2):
        try:
            raw = resolved.provider.generate_json(
                "answer", RAG_SYSTEM, user_prompt, {"question": question, "blocks": blocks}
            )
            if isinstance(raw, dict):
                break
        except Exception as exc:
            last_exc = exc
            if resolved.is_demo:
                break
            logger.warning("RAG attempt %d failed: %s", attempt + 1, exc)
    if not isinstance(raw, dict):
        raise ProviderError(f"The answer could not be generated: {last_exc}")

    result = validate_answer(raw, blocks, question)
    rt.last_llm_is_demo = resolved.is_demo
    logger.info(
        "Asked lecture (scope=%s lecture=%s) -> answered=%s sources=%d provider=%s",
        scope, lecture_id, result.answered, len(result.sources), resolved.provider.name,
    )
    _persist_question(
        rt, qid=qid, lecture_id=lecture_id, user_id=user_id, scope=scope,
        question=question, result=result, created_at=created_at,
    )
    return _ask_response(qid, question, scope, lecture_id, result, created_at)


def _ask_response(
    qid: str,
    question: str,
    scope: str,
    lecture_id: str | None,
    result: ValidatedAnswer,
    created_at: str,
) -> dict[str, Any]:
    return {
        "id": qid,
        "question": question,
        "answer": result.answer,
        "answered": result.answered,
        "sources": [s.as_dict() for s in result.sources],
        "scope": scope,
        "lecture_id": lecture_id,
        "topic": result.topic,
        "created_at": created_at,
    }


__all__ = ["ask_lecture", "RAG_SYSTEM", "REFUSAL_TEXT"]
