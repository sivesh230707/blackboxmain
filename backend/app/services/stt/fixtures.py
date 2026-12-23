from __future__ import annotations

from typing import Any

# Demo transcripts used only when the local Whisper model is not available (or
# BACKBOX_STT_BACKEND=demo) for the bundled narration files. Real uploads are never
# given a fabricated transcript: they fail with a clear error instead.

_SAMPLE_1: list[tuple[float, float, str]] = [
    (0.4, 4.8, "Last time we looked at how a process sees memory as one contiguous address space."),
    (5.0, 9.6, "Today we make that concrete with paging. We divide virtual memory into fixed-size pages and physical memory into frames of the same size."),
    (9.9, 14.8, "Every virtual address has a page number and an offset. The page table translates the page number into a frame number, and the offset stays the same."),
    (15.0, 19.4, "So the physical address is the frame number times the page size, plus the offset."),
]
_SAMPLE_2: list[tuple[float, float, str]] = [
    (0.3, 5.3, "Translation only works if it is fast. The translation lookaside buffer, or TLB, caches recent page table entries."),
    (5.5, 10.7, "Let p be the page fault rate. A TLB hit costs the TLB lookup plus one memory access, and a miss costs the TLB lookup plus the page table access."),
    (11.0, 16.1, "That gives us the effective access time: E A T equals one minus p, times the quantity T L B plus memory, plus p times the page fault service time."),
    (16.3, 19.5, "Notice that p multiplies a very large number. Even a tiny page fault rate can hurt performance badly."),
]
_SAMPLE_3: list[tuple[float, float, str]] = [
    (0.3, 5.0, "When a referenced page is not in physical memory, the hardware raises a page fault."),
    (5.3, 10.9, "The operating system finds a free frame, loads the page from disk, updates the page table, and restarts the instruction that faulted."),
    (11.1, 15.9, "Demand paging works because programs have locality. At any moment a process only touches a small working set of pages."),
    (16.1, 19.6, "If the working sets no longer fit and the system spends its time servicing faults, we call that thrashing."),
]


def demo_transcript_for_hint(hint: str) -> list[dict[str, Any]] | None:
    h = (hint or "").lower().replace("\\", "/").split("/")[-1]
    if "sample_1" in h or "_1_" in h or "intro" in h or "address" in h:
        raw = _SAMPLE_1
    elif "sample_2" in h or "_2_" in h or "eat" in h or "tlb" in h:
        raw = _SAMPLE_2
    elif "sample_3" in h or "_3_" in h or "fault" in h or "page" in h:
        raw = _SAMPLE_3
    else:
        return None
    return [
        {"start_ms": int(a * 1000), "end_ms": int(b * 1000), "text": text}
        for a, b, text in raw
    ]
