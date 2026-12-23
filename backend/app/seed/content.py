"""Curated demo content for the seeded lectures.

The main lecture ("Memory & Paging", 52 minutes, 18 formulas) is a complete study
fixture: timestamped transcript, board/formula items, summary and sample questions.
Two shorter past lectures give the archive, filters and "All lectures" scope real data.
"""
from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Lecture 1 — Operating Systems · Lecture 14: Memory & Paging (Today, 52 min)
# ---------------------------------------------------------------------------
MEMORY_TRANSCRIPT: list[tuple[int, str]] = [
    (0, "Okay, let's get started. Last week we looked at how a process sees memory as one big contiguous address space, and we said the hardware and the operating system hide the messy details."),
    (32, "Today we make that concrete with paging. The core idea is simple: we break virtual memory into fixed-size blocks called pages, and physical memory into blocks of exactly the same size called frames."),
    (65, "A quick roadmap for the next fifty minutes. First, address translation and the page table. Then the translation lookaside buffer, which is what makes translation fast enough to be usable."),
    (100, "After that we will work through effective access time, and you will see why even a tiny page fault rate hurts. Then page faults, page replacement policies, and finally thrashing."),
    (135, "One announcement before we dive in: problem set five is due Friday, and the first two questions are on address translation, so today's material is exactly what you need for it."),
    (160, "Let's start with why we don't just give each process a contiguous chunk of physical memory, the way we did with base and limit registers."),
    (192, "The first reason is fragmentation. Different processes need different sizes, and as they come and go we end up with small unusable holes between them. The second reason is growth: a process heap or stack can grow, and there is no guarantee the space right next to it is free."),
    (230, "Paging solves both problems. Logical memory is divided into pages of size S, typically four kilobytes on x86-64. Physical memory is divided into frames of the same size S."),
    (260, "There is no need for the pages of a process to be contiguous in physical memory, and there is no need for all pages of a process to be in memory at once. That second property is what makes virtual memory practical."),
    (292, "Every virtual address is really two things packed together: a page number, which I'll call p, and an offset inside that page, which I'll call d. The offset needs log base two of S bits, and the rest of the address is the page number."),
    (340, "Given a page number p, the page table gives us a frame number f. The offset does not change. So the physical address is f times the page size S, plus the offset d. That is the single most important equation for today. Write it down: P A equals f times S plus d."),
    (385, "Let's do a tiny example so this feels real. Suppose pages are one kilobyte, which is one thousand and twenty-four bytes, and a virtual address is two thousand five hundred and sixty. Divide by one thousand and twenty-four: the page number is two, and the offset is five hundred and twelve."),
    (422, "If the page table entry for page two says frame seven, then the physical address is seven times one thousand and twenty-four plus five hundred and twelve, which is seven thousand six hundred and eighty."),
    (458, "A page table is simply an array indexed by page number. Each entry, called a P T E, holds the frame number plus permission bits: valid, read, write, execute, and a dirty bit that tells us whether the page has been modified."),
    (508, "So how big is this table? For a thirty-two bit virtual address and four kilobyte pages, the number of entries is two to the thirty-second divided by two to the twelfth, which is two to the twentieth, about one million entries."),
    (550, "If each entry is four bytes, that table is four megabytes per process. That does not sound terrible until you remember there are hundreds of processes, and each one needs its own page table."),
    (595, "With a twenty-bit page number, we split it into ten bits for the top level and ten bits for the second level. Each level has one thousand and twenty-four entries. The second level only needs to exist for page ranges the process actually uses."),
    (644, "There is a nice identity here: the total number of address bits n equals the page number bits plus the offset bits, and the offset bits are just log base two of S. For our example, twenty plus twelve equals thirty-two."),
    (690, "The dirty bit matters when a page leaves memory: if it was modified, we have to write it back to disk. If it is clean, we can simply drop it and read a fresh copy from disk later if needed."),
    (740, "But there's a catch, and it's a big one. Every single memory access would now require two memory accesses: one to read the page table entry, and one to read the actual data. That would double memory latency."),
    (778, "That is where the translation lookaside buffer comes in. The TLB is a small, fully associative cache that lives next to the memory management unit and holds recent page number to frame number translations."),
    (820, "When the processor needs a translation, it checks the TLB first. If it hits, the frame number is available immediately. If it misses, the hardware walks the page table in memory, finds the frame, and puts the translation into the TLB for next time."),
    (865, "Most accesses hit because programs have locality, the same reason normal caches work. So in practice the TLB turns two memory accesses into roughly one, for the vast majority of loads and stores."),
    (910, "Let's pause and make the cost precise. We want a formula for average memory access time when paging is in use. This is called effective access time, or E A T."),
    (942, "Let t TLB be the time to look something up in the TLB, t mem be one main memory access, and let p be the probability that the access causes a page fault. The hit probability is one minus p."),
    (985, "On a TLB hit, which is the normal case, the cost is t TLB plus t mem: check the TLB, then do the one real memory access. We assume the page table entry is already in the TLB."),
    (1024, "On a page fault, we still paid for the TLB lookup and then we have to service the fault. That means trapping to the operating system, reading the page from disk, updating the page table, and restarting the instruction. The whole thing costs t TLB plus t fault."),
    (1070, "Put the two cases together, weighted by their probabilities: E A T equals one minus p, times the quantity t TLB plus t mem, plus p, times the quantity t TLB plus t fault. That is the page-fault version of the E A T formula."),
    (1112, "Some textbooks first show a simpler version with no TLB, where a normal access costs just t mem. Then E A T equals one minus p times t mem, plus p times t fault. The TLB version is the one we will use for numbers."),
    (1150, "Now let's put numbers in. Suppose a TLB lookup takes ten nanoseconds, a memory access takes one hundred nanoseconds, and servicing a page fault takes ten milliseconds, which is ten million nanoseconds, because it involves disk."),
    (1195, "With p equal to zero, E A T is one hundred and ten nanoseconds. Now let p be one in one thousand, so one fault per thousand accesses. The fault term is zero point zero zero one times roughly ten million nanoseconds, which is ten thousand nanoseconds."),
    (1235, "So E A T jumps from one hundred and ten nanoseconds to about ten thousand one hundred and ten nanoseconds. A fault rate of zero point one percent makes memory look about a hundred times slower. This is why paging must keep p tiny."),
    (1275, "The fault path is even more expensive than that number suggests. t fault includes the trap overhead, the seek and transfer time to read the page from disk, possibly a write-back if the victim page is dirty, and then restarting the instruction."),
    (1320, "A useful approximation: if the TLB hit ratio is h and we call the cost of a TLB miss E A T miss, then E A T equals h times the quantity t TLB plus t mem, plus one minus h times E A T miss. Use this when you are given a miss penalty instead of a fault rate."),
    (1366, "You can also flip the question around: given a target E A T, what is the largest fault rate we can tolerate? Solve the E A T equation for p. That gives p max equals E A T target minus t TLB minus t mem, over t fault minus t mem."),
    (1415, "Check the intuition: if the target is close to one memory access, the allowed fault rate is essentially zero. Even a ten percent tolerance above the hit cost leaves you only a tiny fraction of a percent of faults."),
    (1460, "Okay, so what actually happens on a page fault? Let's walk through the hardware and operating system dance step by step, because this is a favorite exam question."),
    (1502, "First, the memory management unit looks up the page table entry and sees that the valid bit is zero. That means the page is not resident in physical memory. It raises a page fault trap, and the operating system's fault handler runs."),
    (1544, "Second, the operating system checks whether the reference is legal. If the address is not in the process's address space, the process is killed for a segmentation fault. If it is legal, the OS finds a free frame. If there is no free frame, it must choose a victim page and evict it."),
    (1590, "Third, if the victim page is dirty, it is written back to disk. Then the operating system issues a disk read for the page that faulted and blocks the process while the I/O completes."),
    (1630, "Fourth, when the read finishes, the OS updates the page table entry with the frame number, sets the valid bit, and marks the page as clean. Finally it restarts the instruction that faulted. The process never knows anything happened, except that the instruction took much longer."),
    (1680, "Now, why is p so small in the first place? The answer is locality. Programs do not access memory uniformly. At any moment they loop over a small set of pages, and that set changes slowly."),
    (1720, "The working set of a process at time t, with window delta, is the set of pages the process has referenced in the last delta time. If the working sets of all processes fit in physical memory, faults are rare. If they don't, the system thrashes."),
    (1765, "Let's make the fault rate concrete. The fault rate p is the number of page faults divided by the number of memory accesses in some interval. In steady state with good locality it is often below one in ten thousand."),
    (1805, "What is the fault service time? Break it into pieces: t fault equals t trap, plus t disk for the page read, plus w times t write when the victim is dirty, plus t restart. The disk term dominates by orders of magnitude."),
    (1850, "When we cannot keep all pages in memory, we need a replacement policy. The question is: when a page fault occurs and all frames are full, which page do we evict? We will look at three policies: FIFO, LRU, and optimal."),
    (1895, "FIFO, first in first out, evicts the page that has been in memory the longest. The victim is the page with the smallest load time. It is easy to implement with a queue, but it ignores how often or how recently a page is used."),
    (1935, "LRU, least recently used, evicts the page whose last reference is furthest in the past. The victim is the page with the smallest last-used time. It approximates optimal because of locality: if a page was used recently, it will probably be used again soon."),
    (1975, "Optimal policy, also called Belady's algorithm or MIN, evicts the page that will not be used for the longest time in the future. The victim has the largest next-use time. It is impossible to implement without knowing the future, but it is a useful benchmark."),
    (2020, "Let's run the classic reference string: seven, zero, one, two, zero, three, zero, four, two, three, zero, three, two, one, two, zero, one, seven, zero, one. With three frames, FIFO gives fifteen faults, LRU gives twelve, and optimal gives nine."),
    (2075, "Notice the pattern. LRU beats FIFO on this string. Why? Because FIFO evicts pages that were loaded long ago even if they were used very recently. A page can be old in the queue but hot in the program."),
    (2120, "Now here is a strange result. With FIFO, adding more frames can sometimes increase the number of page faults. On the reference string one, two, three, four, one, two, five, one, two, three, four, five, FIFO has more faults with four frames than with three."),
    (2165, "That is Belady's anomaly: faults under FIFO with f plus one frames is greater than faults with f frames. It happens because FIFO does not have the stack property. LRU and optimal never suffer from it."),
    (2210, "The stack property means the set of pages in memory with n frames is always a subset of the pages in memory with n plus one frames. That is why LRU and optimal are called stack algorithms."),
    (2255, "In practice, exact LRU is expensive because you would have to update a timestamp on every memory reference. Real systems approximate it with reference bits and a second-chance clock, and Linux and Windows both use clock-like approximations."),
    (2305, "Let's connect replacement to the working set idea. Suppose each process needs about delta pages in its working set. If the sum of all working sets exceeds the number of available frames, processes steal frames from each other."),
    (2350, "When that happens, every process faults, the operating system runs the page fault handler, and almost no useful work gets done. CPU utilization collapses while disk I/O is saturated. This is thrashing."),
    (2395, "The formal condition for thrashing is that the sum of the working set sizes exceeds the frames available. The cure is admission control: the operating system should not run more processes than can keep their working sets resident."),
    (2440, "Let's work a numeric example with E A T. Same machine: t TLB ten nanoseconds, t mem one hundred nanoseconds, t fault ten milliseconds. What fault rate keeps E A T at most one hundred and twenty nanoseconds?"),
    (2490, "Plug into the p max formula. The numerator is one hundred and twenty minus ten minus one hundred, which is ten nanoseconds. The denominator is roughly ten million nanoseconds. So p max is about one in a million, one times ten to the minus six."),
    (2535, "That is a striking result. If you want memory to feel like normal RAM within ten percent, at most one access in a million can fault. This is why operating systems work so hard on prefetching, page replacement and avoiding thrashing."),
    (2580, "Let's also compute a page table size example for a thirty-two bit machine with four kilobyte pages and four-byte entries. One million entries times four bytes is four megabytes per process for a single-level table."),
    (2630, "With two levels, ten bits plus ten bits, each second-level table is one thousand and twenty-four entries times four bytes, or four kilobytes. A process that uses only a few megabytes of memory needs only a handful of second-level tables, a tiny fraction of four megabytes."),
    (2675, "Let me mention two extensions that we will cover next week, briefly. Copy-on-write lets a parent and child share pages after fork until one of them writes. When a write happens, the OS copies just that page."),
    (2720, "The second extension is page size. Larger pages mean fewer page table entries and fewer TLB misses, but more internal fragmentation. Smaller pages do the opposite. Modern systems often use huge pages for exactly this trade-off."),
    (2765, "And one more term: internal fragmentation. If a process needs ten kilobytes and pages are four kilobytes, it gets three pages, twelve kilobytes, and the last two kilobytes are wasted inside the last page."),
    (2810, "So let's recap the examinable formulas. Address translation: P A equals f times S plus d. Page table entries: two to the n over S. E A T: one minus p times t TLB plus t mem, plus p times t TLB plus t fault."),
    (2860, "Then the p max formula, the fault rate definition, the three replacement rules, Belady's anomaly, the working set definition and the thrashing condition. If you can explain what each symbol means, you can reconstruct each one."),
    (2905, "Before we stop, a quick check: why doesn't a TLB miss necessarily mean a page fault? Because a TLB miss only means the translation isn't cached. The page table may still say the page is valid and resident in memory. The hardware walks the table and continues."),
    (2950, "And why is a dirty page more expensive to evict than a clean page? Because a clean page can just be dropped; its disk copy is still valid. A dirty page has to be written back to disk before its frame can be reused."),
    (3000, "One last piece of advice, especially for the problem set. When you compute E A T, always write down your units first, ideally nanoseconds. Mixing milliseconds and nanoseconds is the single most common arithmetic mistake on this topic."),
    (3045, "That's it for today. Next time we will look at copy-on-write in detail, and then we start the file systems module. Read chapter nine, sections one through four, and try problems five and six."),
]

MEMORY_TRANSCRIPT.sort(key=lambda x: x[0])

# Board captures (photo of the whiteboard) and the items extracted from each.
MEMORY_CAPTURES: list[dict[str, Any]] = [
    {"key": "translation", "offset": 340, "image": "board_translation.png", "mime": "image/png", "name": "board_translation.png"},
    {"key": "eat", "offset": 910, "image": "board_eat.png", "mime": "image/png", "name": "board_eat.png"},
    {"key": "pagefault", "offset": 1460, "image": "board_pagefault.png", "mime": "image/png", "name": "board_pagefault.png"},
]

MEMORY_BOARD: list[dict[str, Any]] = [
    # --- address translation ---
    {
        "offset": 260, "kind": "formula", "title": "Virtual Address Decomposition",
        "latex": r"\mathrm{VA} = p \times S + d",
        "description": "A virtual address splits into a page number p and an offset d. The offset needs log2(S) bits and selects a byte inside the page.",
        "source_text": "VA = p × S + d",
    },
    {
        "offset": 340, "kind": "formula", "title": "Address Translation",
        "latex": r"\mathrm{PA} = f \times S + d",
        "description": "The physical address is the frame number f times the page size S, plus the unchanged offset d. The page table maps p to f.",
        "source_text": "PA = frame × page size + offset",
        "capture": "translation",
    },
    {
        "offset": 340, "kind": "diagram", "title": "Virtual to physical address translation",
        "description": "A virtual address is split into a page number and an offset. The page number indexes the page table, which yields the frame number. The frame number and the original offset are then concatenated to form the physical address; the offset bypasses the page table unchanged.",
        "source_text": "virtual address -> page table -> physical address",
        "capture": "translation",
    },
    {
        "offset": 340, "kind": "text", "title": "Offset stays unchanged",
        "description": "Because pages and frames are the same size S, the offset inside the page is identical to the offset inside the frame. Only the page number is translated.",
        "source_text": "offset stays unchanged",
        "capture": "translation",
    },
    # --- page table sizing ---
    {
        "offset": 508, "kind": "formula", "title": "Page Table Entries",
        "latex": r"N_{\mathrm{PTE}} = \frac{2^{n}}{S}",
        "description": "Number of page table entries for an n-bit virtual address and page size S bytes. For 32-bit addresses and 4 KB pages this is 2^20, about one million entries.",
        "source_text": "N = 2^n / S",
    },
    {
        "offset": 550, "kind": "formula", "title": "Page Table Size",
        "latex": r"\mathrm{Size}_{\mathrm{PT}} = N_{\mathrm{PTE}} \times e",
        "description": "Total bytes of a single-level page table: entries times entry size e. One million entries at 4 bytes each is 4 MB per process.",
        "source_text": "Size = N × e",
    },
    {
        "offset": 644, "kind": "formula", "title": "Address Bits Split",
        "latex": r"n = b_{\mathrm{page}} + b_{\mathrm{offset}}, \qquad b_{\mathrm{offset}} = \log_2 S",
        "description": "The address width is the page-number bits plus the offset bits; the offset field is log2 of the page size. With 4 KB pages, 20 + 12 = 32 bits.",
        "source_text": "n = page bits + offset bits",
    },
    {
        "offset": 740, "kind": "formula", "title": "Two-Level Page Table Size",
        "latex": r"\mathrm{Size}_{\mathrm{PT}} = \sum_{i=1}^{k} N_i \times e",
        "description": "For a multi-level page table, add up only the tables that exist. A 32-bit two-level scheme needs a 4 KB second-level table per used 4 MB region instead of one 4 MB flat table.",
        "source_text": "two-level tables allocated on demand",
    },
    # --- EAT ---
    {
        "offset": 910, "kind": "formula", "title": "Effective Access Time (EAT)",
        "latex": r"\mathrm{EAT} = (1-p)\left(t_{\mathrm{TLB}} + t_{\mathrm{mem}}\right) + p\left(t_{\mathrm{TLB}} + t_{\mathrm{fault}}\right)",
        "description": "Average time per memory access: with probability 1 − p it is a TLB hit costing t_TLB + t_mem; with probability p it is a page fault costing t_TLB + t_fault.",
        "source_text": "EAT = (1 − p)(tTLB + tmem) + p(tTLB + tfault)",
        "capture": "eat",
    },
    {
        "offset": 910, "kind": "text", "title": "Why the fault rate dominates",
        "description": "t_fault is a disk access, millions of nanoseconds, while a hit costs roughly 110 ns. Multiplying a huge fault cost by even a tiny p can increase EAT by orders of magnitude.",
        "source_text": "small p × huge fault cost -> EAT can explode",
        "capture": "eat",
    },
    {
        "offset": 1112, "kind": "formula", "title": "EAT without TLB",
        "latex": r"\mathrm{EAT} = (1-p)\,t_{\mathrm{mem}} + p\,t_{\mathrm{fault}}",
        "description": "Simplified form when translations are ignored: a normal access costs one memory access t_mem, a fault costs t_fault.",
        "source_text": "EAT = (1 − p) t_mem + p t_fault",
    },
    {
        "offset": 1320, "kind": "formula", "title": "EAT with TLB Hit Ratio",
        "latex": r"\mathrm{EAT} = h\left(t_{\mathrm{TLB}} + t_{\mathrm{mem}}\right) + (1-h)\,\mathrm{EAT}_{\mathrm{miss}}",
        "description": "Use this form when you know the TLB hit ratio h and the cost of a miss, instead of the page fault rate. A TLB miss is usually just a page table walk, not a page fault.",
        "source_text": "EAT = h(tTLB + tmem) + (1 − h) EATmiss",
    },
    {
        "offset": 1366, "kind": "formula", "title": "Maximum Tolerable Fault Rate",
        "latex": r"p_{\max} = \frac{\mathrm{EAT}_{\mathrm{target}} - t_{\mathrm{TLB}} - t_{\mathrm{mem}}}{t_{\mathrm{fault}} - t_{\mathrm{mem}}}",
        "description": "Solving the EAT equation for p gives the largest fault rate that still meets a target access time. A 120 ns target on the lecture machine gives p_max ≈ 10^-6.",
        "source_text": "solve EAT = target for p",
    },
    # --- page faults ---
    {
        "offset": 1460, "kind": "formula", "title": "Page Fault Rate",
        "latex": r"p = \frac{\text{page faults}}{\text{memory accesses}}",
        "description": "The fraction of memory references that cause a page fault. With good locality it is often below 1 in 10,000; EAT requires it to be around 1 in 1,000,000 for a 10% slowdown.",
        "source_text": "p = page faults / memory accesses",
        "capture": "pagefault",
    },
    {
        "offset": 1460, "kind": "diagram", "title": "Handling a page fault",
        "description": "Six steps: (1) a page reference finds the valid bit clear, (2) the MMU traps to the OS, (3) the OS finds a free frame or evicts a victim, (4) the page is loaded from disk, (5) the page table entry is updated and marked valid, (6) the faulting instruction is restarted. The loop returns to the original reference, which now succeeds.",
        "source_text": "6-step page fault handling loop",
        "capture": "pagefault",
    },
    {
        "offset": 1460, "kind": "text", "title": "Locality saves demand paging",
        "description": "Demand paging performs well because programs have locality: at any moment a process only touches a small working set of pages. When working sets no longer fit, the system thrashes.",
        "source_text": "locality · working set · thrashing",
        "capture": "pagefault",
    },
    {
        "offset": 1805, "kind": "formula", "title": "Page Fault Service Time",
        "latex": r"t_{\mathrm{fault}} = t_{\mathrm{trap}} + t_{\mathrm{disk}} + w \cdot t_{\mathrm{write}} + t_{\mathrm{restart}}",
        "description": "Fault service time is the trap overhead plus the disk read, plus a write-back of w times t_write when the evicted victim is dirty, plus the cost of restarting the instruction.",
        "source_text": "t_fault = trap + disk + w·write + restart",
    },
    # --- replacement policies ---
    {
        "offset": 1895, "kind": "formula", "title": "FIFO Replacement",
        "latex": r"\text{victim} = \arg\min_{x \in F}\, t_{\mathrm{loaded}}(x)",
        "description": "First-in first-out evicts the page that was loaded into memory earliest. Simple queue implementation, but it ignores recent use and can suffer Belady's anomaly.",
        "source_text": "evict oldest loaded page",
    },
    {
        "offset": 1935, "kind": "formula", "title": "LRU Replacement",
        "latex": r"\text{victim} = \arg\min_{x \in F}\, t_{\mathrm{last}}(x)",
        "description": "Least recently used evicts the page whose most recent reference is furthest in the past. It uses locality, is a stack algorithm and never shows Belady's anomaly.",
        "source_text": "evict least recently used page",
    },
    {
        "offset": 1975, "kind": "formula", "title": "Optimal (MIN) Replacement",
        "latex": r"\text{victim} = \arg\max_{x \in F}\, t_{\mathrm{next}}(x)",
        "description": "Belady's optimal policy evicts the page whose next use is furthest in the future. Not implementable online, but the benchmark for fault counts: 9 faults on the classic string.",
        "source_text": "evict page used furthest in future",
    },
    {
        "offset": 2165, "kind": "formula", "title": "Belady's Anomaly",
        "latex": r"\mathrm{faults}_{\mathrm{FIFO}}(f+1) > \mathrm{faults}_{\mathrm{FIFO}}(f)",
        "description": "With FIFO, adding one more frame can increase the number of page faults. It happens because FIFO lacks the stack property; LRU and optimal are immune.",
        "source_text": "more frames, more faults under FIFO",
    },
    # --- working set / thrashing ---
    {
        "offset": 1720, "kind": "formula", "title": "Working Set",
        "latex": r"W(t, \Delta) = \{\, x \mid x \text{ referenced in } [t-\Delta,\, t] \,\}",
        "description": "The working set at time t with window Δ is the set of pages referenced during the last Δ time units. It approximates the pages a process needs resident right now.",
        "source_text": "pages used in the last Δ time",
    },
    {
        "offset": 2395, "kind": "formula", "title": "Thrashing Condition",
        "latex": r"\sum_{i=1}^{n} \left| W_i(t, \Delta) \right| > F_{\mathrm{avail}} \;\Longrightarrow\; \text{thrashing}",
        "description": "If the sum of all processes' working set sizes exceeds the available frames, processes thrash: CPU utilization collapses while the system services page faults. The cure is admission control.",
        "source_text": "sum of working sets > frames => thrashing",
    },
]

MEMORY_SUMMARY: dict[str, Any] = {
    "overview": (
        "Memory & Paging explains how virtual memory becomes practical: logical memory is split into fixed-size pages and physical memory into frames of the same size, so a virtual address is translated by replacing the page number with a frame number while the offset stays unchanged. "
        "The lecture derives the effective access time formula, shows with numbers why even a 0.1% page fault rate makes memory roughly a hundred times slower, and covers the TLB, page fault handling, replacement policies (FIFO, LRU and optimal), Belady's anomaly, working sets and thrashing. "
        "It closes with worked examples for page table size and p_max, plus the examinable formula recap."
    ),
    "takeaways": [
        "Address translation replaces the page number p with a frame number f and leaves the offset d untouched: PA = f × S + d. The TLB caches recent translations so most accesses cost one memory reference instead of two.",
        "EAT = (1 − p)(t_TLB + t_mem) + p(t_TLB + t_fault). Because t_fault is a disk access, even p = 0.001 raises EAT from about 110 ns to about 10,110 ns; keeping EAT within 10% of a hit requires p ≈ 10^-6.",
        "A page fault traps to the OS, which validates the reference, finds or evicts a frame (writing back a dirty victim), loads the page, updates the PTE and restarts the instruction.",
        "FIFO evicts the oldest loaded page and can show Belady's anomaly; LRU evicts the least recently used page; optimal (MIN) evicts the page used furthest in the future and is only a benchmark. On the classic 20-reference string with 3 frames: FIFO 15, LRU 12, optimal 9 faults.",
        "The working set W(t, Δ) is the set of pages referenced in the last Δ time. If the sum of working sets exceeds available frames, the system thrashes; admission control is the cure.",
        "For 32-bit addresses with 4 KB pages there are 2^20 entries (4 MB per process flat); a two-level 10 + 10 split allocates 4 KB second-level tables only for used regions.",
    ],
    "key_terms": [
        {"term": "Virtual memory", "definition": "An abstraction that gives each process its own logical address space, mapped onto physical frames.", "timestamp_ms": 32000},
        {"term": "Page", "definition": "A fixed-size block of logical memory (typically 4 KB) that is the unit of translation and transfer.", "timestamp_ms": 230000},
        {"term": "Frame", "definition": "A physical memory block of the same size as a page; the page table maps pages to frames.", "timestamp_ms": 230000},
        {"term": "Page table", "definition": "A per-process array indexed by page number whose entries hold frame numbers and permission bits.", "timestamp_ms": 458000},
        {"term": "PTE", "definition": "Page table entry: frame number plus valid, read/write/execute and dirty bits.", "timestamp_ms": 458000},
        {"term": "TLB", "definition": "Translation lookaside buffer: a small fast cache of recent page-to-frame translations that avoids a page table walk on a hit.", "timestamp_ms": 778000},
        {"term": "Effective access time (EAT)", "definition": "The probability-weighted average time of a memory access including TLB lookup and page fault service.", "timestamp_ms": 910000},
        {"term": "Page fault", "definition": "A trap raised when a referenced page is not resident in physical memory (valid bit zero) and must be loaded from disk.", "timestamp_ms": 1502000},
        {"term": "Belady's anomaly", "definition": "The case where FIFO produces more page faults with more frames; LRU and optimal do not have this problem.", "timestamp_ms": 2165000},
        {"term": "Working set", "definition": "The set of pages a process has referenced in the last Δ time units.", "timestamp_ms": 1720000},
        {"term": "Thrashing", "definition": "A collapse in useful work when the sum of working sets exceeds available frames, so most time is spent servicing page faults.", "timestamp_ms": 2350000},
        {"term": "Internal fragmentation", "definition": "Wasted space in the last page allocated to a process when its size is not a multiple of the page size.", "timestamp_ms": 2765000},
    ],
}

# (question, answer, topic, [(timestamp_ms, kind, quote)], minutes_before_now_offset)
MEMORY_QUESTIONS: list[dict[str, Any]] = [
    {
        "question": "What is the effective access time formula?",
        "answer": "The lecture gives EAT = (1 − p)(t_TLB + t_mem) + p(t_TLB + t_fault), where p is the page fault rate. With probability 1 − p the access hits and costs the TLB lookup plus one memory access; with probability p it faults and costs the TLB lookup plus servicing the fault.",
        "topic": "Effective access time",
        "sources": [(910000, "formula", "EAT = (1-p)(t_TLB + t_mem) + p(t_TLB + t_fault)"), (1070000, "transcript", "E A T equals one minus p, times the quantity t TLB plus t mem, plus p, times t TLB plus t fault.")],
    },
    {
        "question": "Why does a 0.1% page fault rate slow memory down so much?",
        "answer": "Because the fault cost is multiplied by a huge number: a TLB lookup is 10 ns, memory is 100 ns, but servicing a page fault takes 10 ms (10,000,000 ns). At p = 0.001 the fault term alone is 0.001 × 10,000,000 ns = 10,000 ns, so EAT rises from about 110 ns to about 10,110 ns — roughly a hundred times slower.",
        "topic": "Effective access time",
        "sources": [(1195000, "transcript", "The fault term is zero point zero zero one times roughly ten million nanoseconds, which is ten thousand nanoseconds."), (1235000, "transcript", "A fault rate of zero point one percent makes memory look about a hundred times slower.")],
    },
    {
        "question": "What fault rate keeps EAT within ten percent of a TLB hit?",
        "answer": "About one in a million. Solving for p gives p_max = (EAT_target − t_TLB − t_mem) / (t_fault − t_mem). With a 120 ns target, the numerator is 10 ns and the denominator is roughly 10,000,000 ns, so p_max ≈ 10^-6.",
        "topic": "Effective access time",
        "sources": [(1366000, "formula", "p_max = (EAT_target − t_TLB − t_mem) / (t_fault − t_mem)"), (2490000, "transcript", "So p max is about one in a million, one times ten to the minus six.")],
    },
    {
        "question": "How do you compute EAT when you only know the TLB hit ratio?",
        "answer": "Use EAT = h(t_TLB + t_mem) + (1 − h) × EAT_miss, where h is the TLB hit ratio and EAT_miss is the cost when the translation is not in the TLB. The lecture notes a TLB miss is usually just a page table walk, not a page fault.",
        "topic": "Effective access time",
        "sources": [(1320000, "formula", "EAT = h(t_TLB + t_mem) + (1 − h) EAT_miss"), (1320000, "transcript", "E A T equals h times the quantity t TLB plus t mem, plus one minus h times E A T miss.")],
    },
    {
        "question": "What does the TLB do?",
        "answer": "The translation lookaside buffer is a small, fully associative cache next to the MMU that holds recent page-number-to-frame-number translations. On a hit the frame number is available immediately; on a miss the hardware walks the page table in memory and caches the translation for next time.",
        "topic": "TLB",
        "sources": [(778000, "transcript", "The TLB is a small, fully associative cache that lives next to the memory management unit and holds recent page number to frame number translations."), (820000, "transcript", "If it hits, the frame number is available immediately. If it misses, the hardware walks the page table in memory.")],
    },
    {
        "question": "Does a TLB miss mean a page fault?",
        "answer": "No. A TLB miss only means the translation is not cached. The page table entry may still show the page is valid and resident in memory, in which case the hardware walks the page table and continues. A page fault happens only when the valid bit is zero and the page must be loaded from disk.",
        "topic": "TLB",
        "sources": [(2905000, "transcript", "A TLB miss only means the translation isn't cached. The page table may still say the page is valid and resident in memory.")],
    },
    {
        "question": "Why is the TLB usually effective?",
        "answer": "Because programs have locality. They loop over a small set of pages, so most translations are repeats and hit in the TLB, turning two memory accesses per reference into roughly one.",
        "topic": "TLB",
        "sources": [(865000, "transcript", "Most accesses hit because programs have locality, the same reason normal caches work. So in practice the TLB turns two memory accesses into roughly one.")],
    },
    {
        "question": "What happens step by step during a page fault?",
        "answer": "The MMU finds the valid bit clear and traps to the OS. The OS checks the reference is legal, finds a free frame or evicts a victim, writes the victim back to disk if it is dirty, and loads the faulting page from disk. It then updates the PTE with the frame number, sets the valid bit, and restarts the instruction that faulted.",
        "topic": "Page fault handling",
        "sources": [(1460000, "formula", "Page fault handling: 6-step trap, evict, load, update PTE, restart loop"), (1630000, "transcript", "The OS updates the page table entry with the frame number, sets the valid bit, and marks the page as clean. Finally it restarts the instruction that faulted.")],
    },
    {
        "question": "Why is a dirty page more expensive to evict than a clean page?",
        "answer": "A clean page can simply be dropped because its disk copy is still valid. A dirty page has been modified, so it must be written back to disk before its frame can be reused — that write-back is the w · t_write term in the fault service time.",
        "topic": "Page fault handling",
        "sources": [(2950000, "transcript", "A dirty page has to be written back to disk before its frame can be reused."), (1805000, "formula", "t_fault = t_trap + t_disk + w·t_write + t_restart")],
    },
    {
        "question": "What is Belady's anomaly?",
        "answer": "With FIFO replacement, adding more frames can increase the number of page faults: faults_FIFO(f + 1) > faults_FIFO(f). It happens because FIFO lacks the stack property. LRU and optimal are stack algorithms and never show the anomaly.",
        "topic": "Belady's anomaly",
        "sources": [(2165000, "formula", "faults_FIFO(f+1) > faults_FIFO(f)"), (2165000, "transcript", "That is Belady's anomaly: faults under FIFO with f plus one frames is greater than faults with f frames.")],
    },
    {
        "question": "How many page table entries does a 32-bit address space with 4 KB pages need?",
        "answer": "2^32 / 2^12 = 2^20, about one million entries. With 4-byte entries that is a 4 MB single-level page table per process, which is why systems split the page number into levels.",
        "topic": "Page table size",
        "sources": [(508000, "formula", "N_PTE = 2^n / S = 2^20 ≈ 1,048,576 entries"), (550000, "formula", "Size_PT = N_PTE × e = 4 MB per process")],
    },
    {
        "question": "How big is a two-level page table?",
        "answer": "With a 20-bit page number split into 10 + 10 bits, each second-level table has 1024 entries × 4 bytes = 4 KB, and second-level tables exist only for page ranges the process actually uses. A process using a few megabytes needs only a handful of them instead of a flat 4 MB table.",
        "topic": "Page table size",
        "sources": [(740000, "formula", "Two-level page table size: sum of N_i × e over allocated tables"), (2630000, "transcript", "Each second-level table is one thousand and twenty-four entries times four bytes, or four kilobytes.")],
    },
    {
        "question": "What is the difference between FIFO and LRU page replacement?",
        "answer": "FIFO evicts the page that was loaded earliest, regardless of how often it is used. LRU evicts the page whose last reference is furthest in the past. LRU follows locality, is a stack algorithm, never shows Belady's anomaly, and beat FIFO on the classic reference string (12 faults versus 15 with three frames).",
        "topic": "Page replacement",
        "sources": [(1895000, "formula", "FIFO: victim = argmin t_loaded(x)"), (1935000, "formula", "LRU: victim = argmin t_last(x)"), (2020000, "transcript", "With three frames, FIFO gives fifteen faults, LRU gives twelve, and optimal gives nine.")],
    },
    {
        "question": "How many page faults do FIFO, LRU and optimal produce on the classic reference string?",
        "answer": "With three frames, FIFO gives 15 faults, LRU gives 12, and optimal gives 9 on the 20-reference string 7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2, 1, 2, 0, 1, 7, 0, 1.",
        "topic": "Page replacement",
        "sources": [(2020000, "transcript", "With three frames, FIFO gives fifteen faults, LRU gives twelve, and optimal gives nine.")],
    },
    {
        "question": "What is thrashing and how do we prevent it?",
        "answer": "Thrashing happens when the sum of all processes' working set sizes exceeds the available frames: every process faults, the OS runs the fault handler constantly, and CPU utilization collapses while disk I/O is saturated. The cure is admission control — do not run more processes than can keep their working sets resident.",
        "topic": "Thrashing",
        "sources": [(2395000, "formula", "Σ |W_i(t, Δ)| > F_avail ⇒ thrashing"), (2395000, "transcript", "The cure is admission control: the operating system should not run more processes than can keep their working sets resident.")],
    },
    {
        "question": "What is a working set?",
        "answer": "The working set W(t, Δ) is the set of pages a process has referenced in the last Δ time units. It approximates the pages the process needs resident right now; if all working sets fit in memory, page faults are rare.",
        "topic": "Thrashing",
        "sources": [(1720000, "formula", "W(t, Δ) = pages referenced in [t − Δ, t]"), (1720000, "transcript", "The working set of a process at time t, with window delta, is the set of pages the process has referenced in the last delta time.")],
    },
    {
        "question": "What is internal fragmentation in paging?",
        "answer": "It is the wasted space inside the last page allocated to a process. A process needing 10 KB with 4 KB pages gets three pages (12 KB), so the last 2 KB are unused. Larger pages reduce page table and TLB overhead but increase internal fragmentation.",
        "topic": "Paging basics",
        "sources": [(2765000, "transcript", "If a process needs ten kilobytes and pages are four kilobytes, it gets three pages, twelve kilobytes, and the last two kilobytes are wasted inside the last page.")],
    },
    {
        "question": "What is the capital of France?",
        "answer": "This wasn't covered in the lecture",
        "topic": "Outside lecture scope",
        "answered": False,
        "sources": [],
    },
]

# ---------------------------------------------------------------------------
# Lecture 2 — Operating Systems · Lecture 13: Processes & Threads (Yesterday)
# ---------------------------------------------------------------------------
PROCESSES_TRANSCRIPT: list[tuple[int, str]] = [
    (0, "Today we move from the idea of a process to the mechanisms the operating system uses to create, schedule and coordinate them."),
    (40, "A process is a program in execution. It needs a program counter, registers, a stack, a heap and a set of open files. We store all of that in a process control block."),
    (95, "A thread is a lighter unit of execution inside a process. Threads in the same process share the address space and open files, but each has its own registers, stack and program counter."),
    (150, "Because threads share memory, communication between them is fast, but so are the bugs: a data race happens when two threads access shared data and at least one writes without synchronization."),
    (205, "We use a mutex to protect a critical section. Only the thread holding the lock may execute the section, and every other thread blocks until the lock is released."),
    (260, "A semaphore generalizes a mutex to a counter. A binary semaphore behaves like a lock, while a counting semaphore controls access to a pool of several identical resources."),
    (315, "Context switching is the act of saving one thread's state and restoring another's. It costs direct CPU time plus indirect cost because caches and TLB entries are polluted."),
    (370, "The scheduler decides which ready thread runs next. First come first served is simple, shortest job first minimizes average waiting time, and round robin gives every thread a time slice for fairness."),
    (430, "CPU utilization, throughput, turnaround time, waiting time and response time are the metrics we use to compare scheduling policies."),
    (485, "A deadlock needs four conditions to hold at once: mutual exclusion, hold and wait, no preemption, and circular wait. Break any one of them and deadlock becomes impossible."),
    (540, "The fork system call creates a new child process that is a copy of the parent. The child gets a new process identifier, while the parent receives the child's identifier as the return value."),
    (595, "When a child finishes, it calls exit with a status code. The parent calls wait to collect that status. Until the parent waits, the finished child stays as a zombie process."),
    (650, "To summarise: a process is the protection unit, a thread is the scheduling unit, and every mechanism we saw today exists to balance isolation against sharing."),
]

PROCESSES_BOARD: list[dict[str, Any]] = [
    {
        "offset": 205, "kind": "formula", "title": "Critical Section Safety",
        "latex": r"\text{mutual exclusion} \;\wedge\; \text{progress} \;\wedge\; \text{bounded waiting}",
        "description": "A correct solution to the critical section problem must guarantee mutual exclusion, progress when the section is free, and bounded waiting for every thread that wants to enter.",
        "source_text": "mutex correctness conditions",
    },
    {
        "offset": 260, "kind": "formula", "title": "Semaphore Operations",
        "latex": r"P(S):\; S \leftarrow S - 1;\quad \text{block if } S < 0 \qquad V(S):\; S \leftarrow S + 1;\quad \text{wake one waiter}",
        "description": "The two atomic operations on a semaphore. P (wait) decrements the counter and blocks when it goes negative; V (signal) increments it and wakes a waiting thread.",
        "source_text": "wait / signal on semaphore S",
    },
    {
        "offset": 370, "kind": "formula", "title": "Round Robin Turnaround",
        "latex": r"T_{\mathrm{turnaround}} = T_{\mathrm{completion}} - T_{\mathrm{arrival}}",
        "description": "Turnaround time is completion time minus arrival time. Under round robin with quantum q, a job may be preempted several times before it completes.",
        "source_text": "turnaround = completion − arrival",
    },
    {
        "offset": 485, "kind": "formula", "title": "Coffman Deadlock Conditions",
        "latex": r"\text{deadlock} \iff \text{mutual exclusion} \wedge \text{hold-and-wait} \wedge \text{no preemption} \wedge \text{circular wait}",
        "description": "All four Coffman conditions must hold simultaneously for a deadlock to be possible. Preventing any single one of them prevents deadlock.",
        "source_text": "4 conditions for deadlock",
    },
]

PROCESSES_SUMMARY: dict[str, Any] = {
    "overview": (
        "Processes & Threads reviews the process as the operating system's protection unit and the thread as its scheduling unit. "
        "It covers the process control block, shared-memory data races, mutexes and semaphores, context-switch costs, scheduling objectives, the Coffman conditions for deadlock, and process creation and termination with fork, exit and wait."
    ),
    "takeaways": [
        "A process owns an address space and open files; threads in one process share those but have their own registers, stack and program counter.",
        "Synchronization is required whenever threads share mutable data: mutexes protect a critical section, semaphores generalize the idea to a counter.",
        "Scheduling policies trade off utilization, throughput, turnaround, waiting and response time; round robin favors fairness with a time slice.",
        "Deadlock requires mutual exclusion, hold-and-wait, no preemption and circular wait — all four at once.",
        "fork copies the parent, exit ends the child, wait collects its status, and an uncollected finished child is a zombie.",
    ],
    "key_terms": [
        {"term": "Process control block", "definition": "The kernel record holding a process's registers, address space details and open files.", "timestamp_ms": 40000},
        {"term": "Thread", "definition": "A unit of execution within a process with its own registers, stack and program counter but shared memory.", "timestamp_ms": 95000},
        {"term": "Data race", "definition": "Two threads access shared data, at least one writes, and there is no synchronization.", "timestamp_ms": 150000},
        {"term": "Semaphore", "definition": "A counter with atomic wait and signal operations used to coordinate threads over one or more resources.", "timestamp_ms": 260000},
        {"term": "Deadlock", "definition": "A state where a set of threads each wait for a resource held by another in the set.", "timestamp_ms": 485000},
        {"term": "Zombie", "definition": "A finished child process whose exit status has not yet been collected by its parent.", "timestamp_ms": 595000},
    ],
}

# ---------------------------------------------------------------------------
# Lecture 3 — Computer Networks · Lecture 8: TCP Congestion Control (4 days ago)
# ---------------------------------------------------------------------------
TCP_TRANSCRIPT: list[tuple[int, str]] = [
    (0, "Last time we saw how TCP uses a sliding window to avoid overwhelming the receiver. Today the question is different: how does TCP avoid overwhelming the network itself?"),
    (45, "Congestion is what happens when the offered load approaches or exceeds the capacity of the routers. Queues grow, delay increases, and eventually packets are dropped."),
    (95, "TCP keeps a congestion window, cwnd, at the sender. The number of unacknowledged bytes in flight is limited to the minimum of the receiver window and the congestion window."),
    (145, "In slow start, cwnd begins at one maximum segment size and doubles every round-trip time as acknowledgements arrive. It grows exponentially until it reaches the slow start threshold, ssthresh."),
    (200, "After that, TCP enters congestion avoidance, where cwnd grows by roughly one maximum segment size per round-trip time. That is additive increase, probing gently for more capacity."),
    (260, "On a timeout, which is the strongest signal of congestion, TCP treats the loss as severe: it sets ssthresh to half of the window in flight, drops cwnd to one segment, and starts slow start again."),
    (320, "On three duplicate acknowledgements TCP performs a fast retransmit and fast recovery instead of waiting for a timeout. The thinking is that later segments are still arriving, so the network is not completely stalled."),
    (380, "The classic formula for throughput is roughly one point two two times maximum segment size, divided by the round-trip time times the square root of the loss probability."),
    (440, "We also look at the AIMD sawtooth: the window climbs linearly until a loss halves it. That sawtooth is the signature of TCP congestion control, and it is why multiple flows sharing a bottleneck tend to converge to fairness."),
    (500, "Newer algorithms such as CUBIC, which is the default on Linux, and BBR from Google change how the window grows, but the goal is the same: discover usable capacity without causing congestion collapse."),
    (560, "For the lab this week you will run TCP Reno between two hosts over a link with a one percent loss rate and graph the congestion window. The key thing to look for is the sawtooth and where fast recovery kicks in."),
]

TCP_BOARD: list[dict[str, Any]] = [
    {
        "offset": 145, "kind": "formula", "title": "Slow Start Growth",
        "latex": r"\mathrm{cwnd}(t+1) = 2\,\mathrm{cwnd}(t)\quad \text{while } \mathrm{cwnd} < \mathrm{ssthresh}",
        "description": "Slow start doubles the congestion window every round-trip time until it reaches the slow start threshold.",
        "source_text": "cwnd doubles each RTT",
    },
    {
        "offset": 200, "kind": "formula", "title": "Congestion Avoidance (AIMD)",
        "latex": r"\mathrm{cwnd} \leftarrow \mathrm{cwnd} + \frac{\mathrm{MSS}^2}{\mathrm{cwnd}} \quad \text{per ACK}",
        "description": "Additive increase: in congestion avoidance the window grows by about one maximum segment size per round-trip time, probing for capacity gently.",
        "source_text": "additive increase",
    },
    {
        "offset": 260, "kind": "formula", "title": "Window Halving on Loss",
        "latex": r"\mathrm{ssthresh} = \frac{1}{2}\,\mathrm{cwnd}_{\mathrm{flight}}, \qquad \mathrm{cwnd} \leftarrow 1\,\mathrm{MSS}",
        "description": "On a timeout TCP halves the threshold to the in-flight window and resets the congestion window to one segment, restarting slow start.",
        "source_text": "ssthresh = cwnd/2, cwnd = 1",
    },
    {
        "offset": 380, "kind": "formula", "title": "TCP Throughput (Reno)",
        "latex": r"\mathrm{Throughput} \approx \frac{1.22 \times \mathrm{MSS}}{\mathrm{RTT}\,\sqrt{p}}",
        "description": "Classic Reno throughput model: throughput falls with the square root of the loss probability p and with round-trip time.",
        "source_text": "1.22 · MSS / (RTT · √p)",
    },
]

TCP_SUMMARY: dict[str, Any] = {
    "overview": (
        "TCP Congestion Control explains how TCP protects the network itself from overload. "
        "It introduces the congestion window, slow start and ssthresh, additive increase in congestion avoidance, the timeout response and fast recovery after three duplicate ACKs, the Reno throughput model, and the AIMD sawtooth that drives fairness."
    ),
    "takeaways": [
        "In-flight data is limited by min(receiver window, congestion window); cwnd is the sender's estimate of safe network capacity.",
        "Slow start doubles cwnd each RTT until ssthresh; congestion avoidance then grows it by about one MSS per RTT.",
        "A timeout resets cwnd to 1 MSS and halves ssthresh; three duplicate ACKs trigger fast retransmit and fast recovery.",
        "Reno throughput is approximately 1.22 × MSS / (RTT × √p), so loss probability has a square-root effect on throughput.",
        "The AIMD sawtooth — linear growth, then halving on loss — is what pushes competing flows toward fairness at a bottleneck.",
    ],
    "key_terms": [
        {"term": "Congestion window", "definition": "The sender-side limit on unacknowledged data that keeps the network from being overwhelmed.", "timestamp_ms": 95000},
        {"term": "Slow start", "definition": "An exponential growth phase that doubles the congestion window every RTT until ssthresh is reached.", "timestamp_ms": 145000},
        {"term": "AIMD", "definition": "Additive increase, multiplicative decrease: the sawtooth behaviour TCP uses to probe for capacity and back off on loss.", "timestamp_ms": 440000},
        {"term": "Fast recovery", "definition": "The response to three duplicate ACKs that retransmits the missing segment without waiting for a timeout.", "timestamp_ms": 320000},
    ],
}

ALL_LECTURE_CONTENT = {
    "memory": MEMORY_SUMMARY,
    "processes": PROCESSES_SUMMARY,
    "tcp": TCP_SUMMARY,
}
