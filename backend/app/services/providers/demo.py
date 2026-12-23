from __future__ import annotations

import re
from typing import Any

from ..textutil import derive_topic, meaningful_tokens
from .base import LLMProvider, VisionProvider

_GLOSSARY: list[tuple[str, list[str], str]] = [
    (
        "Virtual memory",
        ["virtual memory"],
        "An abstraction that gives each process its own logical address space, mapped onto physical memory frames.",
    ),
    (
        "Paging",
        ["paging", "page"],
        "Dividing logical memory into fixed-size pages and physical memory into frames of the same size.",
    ),
    (
        "Page table",
        ["page table"],
        "A per-process table that maps virtual page numbers to physical frame numbers.",
    ),
    (
        "TLB",
        ["tlb", "translation lookaside buffer"],
        "A small, fast hardware cache that holds recent virtual-to-physical page translations.",
    ),
    (
        "Effective access time",
        ["effective access time", "eat"],
        "The average time to access memory, combining TLB hits, page-table walks and page-fault service time.",
    ),
    (
        "Page fault",
        ["page fault"],
        "An event raised when a referenced page is not resident in physical memory and must be loaded.",
    ),
    (
        "Thrashing",
        ["thrashing"],
        "A state where the system spends most of its time servicing page faults instead of executing processes.",
    ),
    (
        "Working set",
        ["working set"],
        "The set of pages a process is actively using in a short time window.",
    ),
    (
        "Belady's anomaly",
        ["belady", "anomaly"],
        "The situation where increasing the number of frames increases the number of page faults under FIFO replacement.",
    ),
    (
        "Demand paging",
        ["demand paging"],
        "Loading pages into memory only when they are first referenced.",
    ),
    (
        "Internal fragmentation",
        ["internal fragmentation"],
        "Wasted space inside an allocated page or frame when a process does not use the whole region.",
    ),
]


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", text or "")
    return [p.strip() for p in parts if p.strip()]


_DEF_RE = re.compile(r"\b(is|are)\s+(a|an)\b|\b(refers to|is called|is defined as|is known as)\b", re.IGNORECASE)
_DISCOURSE_RE = re.compile(r"^(so|then|now|okay|and|but|notice|some textbooks|that is why)\b", re.IGNORECASE)
_FORMULA_ASK_RE = re.compile(r"\b(formula|equation|expression|how do you compute|how to compute|calculate|solve)\b", re.IGNORECASE)


def _sentence_score(sent: str, q_tokens: set[str]) -> float:
    toks = meaningful_tokens(sent)
    if not toks:
        return 0.0
    tset = set(toks)
    overlap = tset & q_tokens
    if not overlap:
        return 0.0
    score = float(len(overlap))
    repeats = sum(min(toks.count(t), 3) - 1 for t in overlap)
    score += 0.18 * min(repeats, 4)
    # Sentences that define something tend to answer "what is X" directly.
    if _DEF_RE.search(sent):
        score += 0.55
    # Prefer focused sentences over ones that barely mention a query term.
    score += 0.7 * len(overlap) / len(tset)
    if _DISCOURSE_RE.search(sent):
        score -= 0.25
    if len(sent) < 24:
        score -= 0.3
    if len(sent) > 320:
        score -= 0.35
    return max(score, 0.01)


def _best_sentence(text: str, q_tokens: set[str]) -> tuple[float, str]:
    best_score = 0.0
    best = ""
    for sent in _sentences(text) or [text]:
        score = _sentence_score(sent, q_tokens)
        if score > best_score:
            best_score = score
            best = sent
    return best_score, best


def _formula_parts(block: dict[str, Any]) -> tuple[str, str, str]:
    """Prefer the structured fields attached by make_context_block."""
    if block.get("latex") or block.get("description"):
        title = str(block.get("title") or block.get("topic") or "Formula").strip()
        return title, str(block.get("description") or "").strip(), str(block.get("latex") or "").strip()
    # Fallback: formula chunks have the shape title\ndescription\nLaTeX: ...
    lines = [ln.strip() for ln in str(block.get("text") or "").splitlines() if ln.strip()]
    title = lines[0] if lines else str(block.get("topic") or "Formula")
    latex = ""
    desc_lines: list[str] = []
    for ln in lines[1:]:
        if ln.startswith("LaTeX:"):
            latex = ln[len("LaTeX:") :].strip()
        else:
            desc_lines.append(ln)
    return title, " ".join(desc_lines), latex


class DemoLLM(LLMProvider):
    name = "demo"
    model = "demo-extractive"

    def generate_json(
        self, task: str, system_prompt: str, user_prompt: str, context: dict[str, Any]
    ) -> dict[str, Any]:
        if task == "answer":
            return self._answer(context)
        if task == "summary":
            return self._summary(context)
        if task == "topic":
            return {"topic": derive_topic(str(context.get("question") or ""))}
        return {}

    def _answer(self, ctx: dict[str, Any]) -> dict[str, Any]:
        blocks: list[dict[str, Any]] = list(ctx.get("blocks") or [])
        question = str(ctx.get("question") or "")
        q_tokens = set(meaningful_tokens(question))
        if not blocks or not q_tokens:
            return {"answerable": False, "answer": "", "citations": [], "topic": None}
        asks_formula = bool(_FORMULA_ASK_RE.search(question))

        # candidate: (score, block, answer_text, quote, is_formula)
        candidates: list[tuple[float, dict[str, Any], str, str, bool]] = []
        for b in blocks:
            kind = str(b.get("kind") or "transcript")
            topic = str(b.get("topic") or "")
            if kind == "formula":
                title, desc, latex = _formula_parts(b)
                title_tokens = set(meaningful_tokens(f"{title} {topic}"))
                title_overlap = len(title_tokens & q_tokens)
                desc_score, desc_sent = _best_sentence(desc, q_tokens) if desc else (0.0, "")
                base_sent_score, _ = _best_sentence(str(b.get("text") or ""), q_tokens)
                if title_overlap > 0 and latex:
                    # A formula whose title matches two or more query terms, or any formula
                    # when the student explicitly asks for one, outranks prose. A weak
                    # single-term title match should not beat an actual definition sentence.
                    weight = 2.3 if (asks_formula or title_overlap >= 2) else 1.1
                    score = weight * title_overlap + 0.35 * desc_score + (0.6 if asks_formula else 0.0)
                    text = f"{title} is given by $${latex}$$."
                    if desc_sent:
                        text += f" {desc_sent.rstrip()}"
                    quote = f"{title}: {latex}"
                    candidates.append((score, b, text, quote[:240], True))
                elif base_sent_score > 0:
                    # Formula chunk matched only through its description text.
                    candidates.append((0.55 * base_sent_score + 0.3 * title_overlap, b, desc_sent or str(b.get("text") or "")[:280], (desc_sent or "")[:240], False))
            else:
                topic_tokens = set(meaningful_tokens(topic))
                title_overlap = len(topic_tokens & q_tokens)
                sent_score, sent = _best_sentence(str(b.get("text") or ""), q_tokens)
                score = sent_score + 1.0 * title_overlap
                if sent_score > 0:
                    candidates.append((score, b, sent, sent[:240], False))

        candidates.sort(key=lambda c: c[0], reverse=True)
        if not candidates or candidates[0][0] < 0.5:
            return {"answerable": False, "answer": "", "citations": [], "topic": None}

        top_score, top_block, top_text, top_quote, _top_formula = candidates[0]
        chosen = [candidates[0]]
        seen_text = {top_text.lower()}
        for cand in candidates[1:]:
            score, block, text, _quote, is_formula = cand
            if block["chunk_id"] == top_block["chunk_id"]:
                continue
            if not is_formula and score < max(0.75, 0.5 * top_score):
                continue
            key = text.lower()
            if key in seen_text:
                continue
            # Skip a sentence already contained in what we are about to say.
            if not is_formula and text.lower().rstrip(".") in top_text.lower():
                continue
            seen_text.add(key)
            chosen.append(cand)
            if len(chosen) >= 2:
                break

        parts: list[str] = []
        citations: list[dict[str, Any]] = []
        for _score, block, text, quote, _is_formula in chosen:
            parts.append(f"{text.rstrip()} [[{block['ref']}]]")
            citations.append({"ref": block["ref"], "chunk_id": block["chunk_id"], "quote": quote})
        return {
            "answerable": True,
            "answer": " ".join(parts),
            "citations": citations,
            "topic": derive_topic(question),
        }

    def _summary(self, ctx: dict[str, Any]) -> dict[str, Any]:
        title = str(ctx.get("title") or "This lecture")
        course = str(ctx.get("course") or "")
        transcript = list(ctx.get("transcript") or [])
        formulas = list(ctx.get("formulas") or [])
        boards = list(ctx.get("boards") or [])

        full_text = " ".join(str(t.get("text") or "") for t in transcript)
        label = f"{title} ({course})" if course else title

        topics: list[str] = []
        for f in formulas + boards:
            name = str(f.get("title") or "").strip()
            if name and name.lower() not in {t.lower() for t in topics}:
                topics.append(name)
        if topics:
            if len(topics) == 1:
                topic_phrase = topics[0]
            else:
                topic_phrase = ", ".join(topics[:-1]) + " and " + topics[-1]
            overview = (
                f"{label} builds a working picture of {topic_phrase}. "
                "The lecture moves from the core mechanism to the cost and failure modes that show up in practice."
            )
        else:
            overview = f"{label} develops its main ideas through the recorded explanation and worked examples."
        if transcript:
            first = _sentences(str(transcript[0].get("text") or ""))
            if first:
                overview += f" It opens with: {first[0]}"

        takeaways: list[str] = []
        for f in formulas[:4]:
            name = str(f.get("title") or "Formula").strip()
            expl = str(f.get("explanation") or f.get("description") or "").strip()
            takeaways.append(f"{name}: {expl}" if expl else name)
        for b in boards:
            if len(takeaways) >= 4:
                break
            desc = str(b.get("description") or "").strip()
            if desc and desc not in takeaways:
                takeaways.append(desc)
        if len(takeaways) < 4:
            for seg in transcript:
                for sent in _sentences(str(seg.get("text") or "")):
                    if len(sent) > 40 and len(takeaways) < 4:
                        takeaways.append(sent)
                if len(takeaways) >= 4:
                    break
        if not takeaways:
            takeaways = ["No transcript or board content was captured for this lecture yet."]

        # Key terms from a curated glossary, with first-mentioned timestamps.
        key_terms: list[dict[str, Any]] = []
        lowered = full_text.lower()
        for term, aliases, definition in _GLOSSARY:
            hit = next((a for a in aliases if a in lowered), None)
            if not hit:
                continue
            ts = None
            pattern = re.compile(r"\b" + re.escape(hit) + r"\b", re.IGNORECASE)
            for seg in transcript:
                if pattern.search(str(seg.get("text") or "")):
                    ts = int(seg.get("start_ms") or 0)
                    break
            key_terms.append({"term": term, "definition": definition, "timestamp_ms": ts})
            if len(key_terms) >= 8:
                break
        if not key_terms:
            for f in formulas[:6]:
                name = str(f.get("title") or "").strip()
                if name:
                    key_terms.append(
                        {
                            "term": name,
                            "definition": str(f.get("explanation") or f.get("description") or "")[:200],
                            "timestamp_ms": f.get("timestamp_ms"),
                        }
                    )

        formula_sheet = []
        seen: set[str] = set()
        for f in formulas:
            latex = str(f.get("latex") or "").strip()
            name = str(f.get("name") or f.get("title") or "Formula").strip()
            if not latex or name.lower() in seen:
                continue
            seen.add(name.lower())
            formula_sheet.append(
                {
                    "name": name,
                    "latex": latex,
                    "explanation": str(f.get("explanation") or f.get("description") or ""),
                    "timestamp_ms": f.get("timestamp_ms"),
                }
            )
        return {
            "overview": overview,
            "takeaways": takeaways[:6],
            "key_terms": key_terms[:8],
            "formula_sheet": formula_sheet,
        }


class DemoVision(VisionProvider):
    name = "demo"
    model = "demo-vision"

    def extract_board(
        self, image_bytes: bytes, mime_type: str, hint: str = ""
    ) -> dict[str, Any]:
        h = (hint or "").lower()
        if "translation" in h or "address" in h:
            return {
                "blocks": [
                    {
                        "kind": "formula",
                        "title": "Address Translation",
                        "latex": r"PA = \text{frame} \times \text{page size} + \text{offset}",
                        "description": "Physical address formed from the frame number and the unchanged page offset.",
                        "source_text": "PA = frame × page size + offset",
                    },
                    {
                        "kind": "diagram",
                        "title": "Virtual to physical address translation",
                        "description": "A virtual address is split into a page number and an offset. The page table maps the page number to a frame number while the offset passes through unchanged.",
                    },
                ]
            }
        if "eat" in h or "tlb" in h:
            return {
                "blocks": [
                    {
                        "kind": "formula",
                        "title": "Effective Access Time (EAT)",
                        "latex": r"EAT = (1-p)\,(t_{TLB} + t_{mem}) + p\,(t_{TLB} + t_{page\ fault})",
                        "description": "Average access time with TLB hit probability 1 - p and page-fault probability p.",
                        "source_text": "EAT = (1-p)(t_TLB + t_mem) + p(t_TLB + t_page fault)",
                    },
                    {
                        "kind": "text",
                        "title": "Why the hit ratio matters",
                        "description": "Because a page fault is orders of magnitude slower than a TLB hit, even a small fault rate can dominate effective access time.",
                        "source_text": "A small page-fault rate dominates EAT",
                    },
                ]
            }
        if "fault" in h or "page" in h:
            return {
                "blocks": [
                    {
                        "kind": "formula",
                        "title": "Page Fault Rate",
                        "latex": r"p = \frac{\text{page faults}}{\text{memory accesses}}",
                        "description": "The fraction of memory references that cause a page fault.",
                        "source_text": "p = page faults / memory accesses",
                    },
                    {
                        "kind": "diagram",
                        "title": "Handling a page fault",
                        "description": "The reference traps to the operating system, which finds a free frame, loads the missing page from disk, updates the page table and restarts the faulting instruction.",
                    },
                    {
                        "kind": "text",
                        "title": "Locality saves demand paging",
                        "description": "Demand paging performs well because programs tend to reference a small working set of pages in a short time window.",
                        "source_text": "Programs reference a working set of pages",
                    },
                ]
            }
        return {
            "blocks": [
                {
                    "kind": "text",
                    "title": "Board capture",
                    "description": "No vision model analysed this image. Add a Gemini, OpenAI or Anthropic key in Settings for real board understanding, or name the capture with a sample hint.",
                    "source_text": "Board image stored. Demo provider active.",
                }
            ]
        }
