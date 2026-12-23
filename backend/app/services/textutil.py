from __future__ import annotations

import re

STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are",
    "aren", "as", "at", "be", "because", "been", "before", "being", "below", "between", "both",
    "but", "by", "can", "cannot", "could", "couldn", "did", "didn", "do", "does", "doesn", "doing",
    "don", "down", "during", "each", "few", "for", "from", "further", "had", "hadn", "has", "hasn",
    "have", "haven", "having", "he", "her", "here", "hers", "herself", "him", "himself", "his",
    "how", "i", "if", "in", "into", "is", "isn", "it", "its", "itself", "just", "ll", "me", "more",
    "most", "my", "myself", "no", "nor", "not", "now", "of", "off", "on", "once", "only", "or",
    "other", "our", "ours", "ourselves", "out", "over", "own", "re", "s", "same", "she", "should",
    "shouldn", "so", "some", "such", "t", "than", "that", "the", "their", "theirs", "them",
    "themselves", "then", "there", "these", "they", "this", "those", "through", "to", "too", "under",
    "until", "up", "ve", "very", "was", "wasn", "we", "were", "weren", "what", "when", "where",
    "which", "while", "who", "whom", "why", "will", "with", "won", "would", "wouldn", "you", "your",
    "yours", "yourself", "yourselves", "explain", "tell", "give", "describe", "mean", "means",
    "mean?", "please", "according", "lecture", "class", "professor", "teacher", "today",
}

_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:'[A-Za-z]+)?")


def words(text: str) -> list[str]:
    return [w.lower() for w in _WORD_RE.findall(text or "")]


def meaningful_tokens(text: str, *, keep_numbers: bool = True) -> list[str]:
    out: list[str] = []
    for w in words(text):
        if w in STOPWORDS:
            continue
        if len(w) < 2 and not (keep_numbers and w.isdigit()):
            continue
        if len(w) == 2 and not (keep_numbers and w.isdigit()):
            # Keep important two-letter technical terms.
            if w not in {"os", "pc", "ip", "io", "vm", "tlb", "mmu", "ram", "cpu", "eat", "pt", "kb", "mb", "gb", "ms", "ns"}:
                continue
        out.append(w)
    return out


_ACRONYMS = {"tlb", "mmu", "cpu", "eat", "ram", "os", "io", "fifo", "lru", "tcp", "ipc", "dma", "pt"}


def _title_word(word: str) -> str:
    if word.upper() == word and word.lower() in _ACRONYMS:
        return word.upper()
    if "'" in word:
        head, tail = word.split("'", 1)
        return head.capitalize() + "'" + tail.lower()
    low = word.lower()
    if low in _ACRONYMS:
        return low.upper()
    return low.capitalize() if low.isalpha() else low


def derive_topic(question: str, fallback: str = "General") -> str:
    toks = meaningful_tokens(question)
    if not toks:
        return fallback
    top = toks[:4]
    return " ".join(_title_word(t) for t in top)[:48]
