"""Generate the bundled whiteboard-style sample images used by Simulate device and the seed demo."""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parent.parent / "app" / "assets" / "samples"
W, H = 1280, 800
BG = (246, 243, 236)
INK = (24, 24, 22)
MUTED = (92, 88, 80)
ACCENT = (60, 60, 56)


def font(name: str, size: int):
    for candidate in (
        Path("C:/Windows/Fonts") / name,
        Path("C:/Windows/Fonts/segoepr.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
    ):
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def text(d: ImageDraw.ImageDraw, xy, s, f, fill=INK, anchor="la"):
    d.text(xy, s, font=f, fill=fill, anchor=anchor)


def box(d: ImageDraw.ImageDraw, xy, title, sub="", f=None, title_f=None, fill=(252, 251, 247)):
    x, y, w, h = xy
    d.rounded_rectangle((x, y, x + w, y + h), radius=18, fill=fill, outline=INK, width=3)
    tf = title_f or font("segoepr.ttf", 28)
    if sub:
        text(d, (x + w / 2, y + h / 2 - 14), title, tf, anchor="mm")
        text(d, (x + w / 2, y + h / 2 + 20), sub, f or font("segoeui.ttf", 20), MUTED, anchor="mm")
    else:
        text(d, (x + w / 2, y + h / 2), title, tf, anchor="mm")


def arrow(d: ImageDraw.ImageDraw, p1, p2, width=4):
    d.line((p1, p2), fill=INK, width=width)
    import math

    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0])
    L = 16
    for da in (2.6, -2.6):
        q = (p2[0] + L * math.cos(ang + da), p2[1] + L * math.sin(ang + da))
        d.line((p2, q), fill=INK, width=width)


def save(img: Image.Image, name: str):
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / name, "PNG")
    print("wrote", OUT / name)


def board_translation():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    text(d, (70, 54), "Address Translation", font("segoepr.ttf", 54))
    text(d, (72, 122), "Memory & Paging  ·  Lecture 14", font("segoeui.ttf", 22), MUTED)
    d.line((70, 160, 1210, 160), fill=INK, width=2)
    # virtual address
    text(d, (90, 192), "VIRTUAL ADDRESS", font("segoeui.ttf", 20), MUTED)
    d.rounded_rectangle((90, 220, 520, 318), radius=16, outline=INK, width=3, fill=(252, 251, 247))
    d.line((330, 220, 330, 318), fill=INK, width=3)
    text(d, (210, 270), "page number  p", font("segoepr.ttf", 27), anchor="mm")
    text(d, (425, 270), "offset  d", font("segoepr.ttf", 27), anchor="mm")
    # page table (sits below the page-number half so the offset path stays clear)
    d.rounded_rectangle((80, 388, 380, 502), radius=18, fill=(252, 251, 247), outline=INK, width=3)
    text(d, (230, 432), "page table", font("segoepr.ttf", 28), anchor="mm")
    text(d, (230, 472), "p  →  frame  f", font("segoeui.ttf", 20), MUTED, anchor="mm")
    arrow(d, (215, 318), (215, 386))
    # page table -> frame number cell (routed underneath)
    d.line((320, 502, 320, 668, 860, 668, 860, 662), fill=INK, width=4)
    arrow(d, (860, 668), (860, 660))
    # offset bypass -> offset cell (offset never changes)
    d.line((425, 318, 425, 640, 1075, 640, 1075, 662), fill=ACCENT, width=4)
    arrow(d, (1075, 640), (1075, 660))
    # physical address
    d.rounded_rectangle((760, 560, 1190, 660), radius=16, outline=INK, width=3, fill=(252, 251, 247))
    d.line((995, 560, 995, 660), fill=INK, width=3)
    text(d, (877, 610), "frame number  f", font("segoepr.ttf", 25), anchor="mm")
    text(d, (1092, 610), "offset  d", font("segoepr.ttf", 25), anchor="mm")
    text(d, (1190, 528), "PHYSICAL ADDRESS", font("segoeui.ttf", 20), MUTED, anchor="ra")
    # title annotation
    d.rounded_rectangle((70, 702, 1210, 768), radius=14, outline=(200, 196, 186), width=2)
    text(d, (640, 735), "PA = frame × page size + offset        offset stays unchanged", font("consola.ttf", 27), anchor="mm")
    save(img, "board_translation.png")


def board_eat():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    text(d, (70, 54), "Effective Access Time", font("segoepr.ttf", 54))
    text(d, (72, 122), "How expensive is a page fault?", font("segoeui.ttf", 22), MUTED)
    d.line((70, 160, 1210, 160), fill=INK, width=2)
    # big formula box
    d.rounded_rectangle((80, 210, 1200, 390), radius=24, outline=INK, width=4, fill=(252, 251, 247))
    text(d, (640, 262), "EAT = (1 − p) · (tTLB + tmem) + p · (tTLB + tfault)", font("consola.ttf", 29), anchor="mm")
    text(d, (640, 332), "p = page fault rate     1 − p = TLB hit ratio", font("segoeui.ttf", 24), MUTED, anchor="mm")
    # left notes
    box(d, (90, 450, 500, 190), "TLB hit", "cost = t TLB + t mem\n≈ 1 memory access", title_f=font("segoepr.ttf", 32))
    box(d, (690, 450, 500, 190), "Page fault", "trap → load page → update table → restart\n≈ disk access (very slow!)", title_f=font("segoepr.ttf", 32))
    text(d, (90, 686), "Small p × huge fault cost", font("segoepr.ttf", 30))
    arrow(d, (530, 702), (590, 702), width=4)
    text(d, (606, 686), "EAT can explode.", font("segoepr.ttf", 30))
    d.line((1010, 700, 1180, 700), fill=INK, width=4)
    text(d, (1180, 720), "example: p = 0.001", font("segoeui.ttf", 20), MUTED, anchor="ra")
    save(img, "board_eat.png")


def board_pagefault():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    text(d, (70, 54), "Handling a Page Fault", font("segoepr.ttf", 54))
    text(d, (72, 122), "Demand paging  ·  locality  ·  working set", font("segoeui.ttf", 22), MUTED)
    d.line((70, 160, 1210, 160), fill=INK, width=2)
    steps = [
        ("1", "Reference page", "not in memory"),
        ("2", "Trap to OS", "page fault"),
        ("3", "Find free frame", "or evict a victim"),
        ("4", "Load page", "from disk"),
        ("5", "Update page table", "mark valid"),
        ("6", "Restart instruction", "retry the access"),
    ]
    positions = [
        (70, 210), (470, 210), (880, 210),
        (880, 430), (470, 430), (70, 430),
    ]
    for (num, title, sub), (x, y) in zip(steps, positions):
        d.rounded_rectangle((x, y, x + 330, y + 160), radius=20, fill=(252, 251, 247), outline=INK, width=3)
        d.ellipse((x + 18, y + 18, x + 66, y + 66), fill=INK)
        text(d, (x + 42, y + 42), num, font("segoeui.ttf", 24), BG, anchor="mm")
        text(d, (x + 82, y + 38), title, font("segoepr.ttf", 25))
        text(d, (x + 26, y + 110), sub, font("segoeui.ttf", 21), MUTED)
    # 1 -> 2 -> 3 across the top row
    arrow(d, (400, 290), (468, 290))
    arrow(d, (800, 290), (878, 290))
    # 3 -> 4 straight down the right column
    arrow(d, (1045, 370), (1045, 428))
    # 4 -> 5 -> 6 right to left across the bottom row
    arrow(d, (880, 510), (802, 510))
    arrow(d, (470, 510), (412, 510))
    arrow(d, (400, 510), (378, 510), width=0) if False else None
    # 6 -> 1 loop back up the left edge
    d.line((70, 510, 42, 510, 42, 290, 64, 290), fill=INK, width=4)
    arrow(d, (48, 290), (68, 290))
    text(d, (70, 690), "Programs have locality: only a small working set is hot at any time.", font("segoepr.ttf", 29))
    text(d, (70, 738), "Too many faults + no room for working sets  =  thrashing.", font("segoepr.ttf", 27), MUTED)
    save(img, "board_pagefault.png")


if __name__ == "__main__":
    if "--check" in sys.argv:
        print("Output directory:", OUT)
    board_translation()
    board_eat()
    board_pagefault()
