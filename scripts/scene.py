"""Procedural pixel-art room rendered to an animated GIF.

Visual direction follows Claude's review: 4-tone material ramps, 4x4 Bayer
dithering, perspective floor, two-layer Ankara skyline, single GIF palette.
"""
from __future__ import annotations

import zlib
from pathlib import Path

from PIL import Image, ImageDraw

from .pixel_font import draw_text

WIDTH = 240
HEIGHT = 150
SCALE = 3
FRAME_COUNT = 16
FRAME_MS = 150

# Claude's palette
WALL_RAMP = [(0x1E, 0x15, 0x2E), (0x2B, 0x1F, 0x3D), (0x3A, 0x2A, 0x52), (0x4D, 0x37, 0x66)]
WOOD_RAMP = [(0x3B, 0x22, 0x20), (0x5A, 0x33, 0x26), (0x7A, 0x4A, 0x32), (0x9C, 0x64, 0x40)]
LIGHT_RAMP = [(0xF2, 0xA6, 0x5A), (0xFF, 0xD3, 0x7A), (0xFF, 0xF4, 0xE0)]
NIGHT_FILL = (0x7A, 0xA2, 0xD6)
SHADOW = (0x1A, 0x10, 0x23)
WALL = WALL_RAMP[1]
FLOOR = WOOD_RAMP[0]
DARK = (0x0E, 0x0B, 0x1E)
CREAM = LIGHT_RAMP[2]
SCREEN_BG = (0x10, 0x23, 0x1C)
SCREEN_TEXT = (0x8F, 0xF0, 0xA4)

LANGUAGE_COLORS = {
    "Python": (0x35, 0x72, 0xA5),
    "JavaScript": (0xF1, 0xE0, 0x5A),
    "TypeScript": (0x31, 0x78, 0xC6),
    "Vue": (0x41, 0xB8, 0x83),
    "CSS": (0x8A, 0x5C, 0xC2),
    "HTML": (0xE3, 0x4F, 0x26),
    "Shell": (0x89, 0xE0, 0x51),
    "Dockerfile": (0x4F, 0x7A, 0x8A),
    "C": (0x8A, 0x92, 0xA6),
    "C++": (0xB8, 0x56, 0x78),
    "C#": (0x78, 0xAA, 0x5A),
    "Rust": (0xC8, 0x68, 0x3C),
    "Go": (0x56, 0xBE, 0xD6),
    "Java": (0xC8, 0x82, 0x46),
    "Markdown": (0x96, 0x96, 0xAA),
    "Ruby": (0xC8, 0x46, 0x46),
    "PHP": (0x82, 0x82, 0xB4),
}
FALLBACK_BOOK_COLORS = [
    (0xBE, 0x60, 0x60),
    (0x6E, 0xAA, 0x82),
    (0xC8, 0xA0, 0x5A),
    (0x78, 0x82, 0xBE),
    (0xB4, 0x6E, 0xAA),
    (0x64, 0xAA, 0xAA),
]
BOOK_LABELS = {
    "Python": "PY",
    "JavaScript": "JS",
    "TypeScript": "TS",
    "Vue": "VU",
    "CSS": "CSS",
    "HTML": "HT",
    "Shell": "SH",
    "Dockerfile": "DK",
    "Rust": "RS",
    "Go": "GO",
    "Java": "JV",
    "Markdown": "MD",
    "Ruby": "RB",
    "PHP": "PHP",
    "C": "C",
    "C++": "C+",
    "C#": "C#",
}

BAYER4 = [
    [0, 8, 2, 10],
    [12, 4, 14, 6],
    [3, 11, 1, 9],
    [15, 7, 13, 5],
]


def truncate(text: str, max_chars: int) -> str:
    """Uppercase first line, shortened with three dots when too long."""
    if max_chars <= 0:
        return ""
    lines = str(text).upper().splitlines()
    clean = " ".join((lines[0] if lines else "").split())
    if len(clean) <= max_chars:
        return clean
    if max_chars <= 3:
        return clean[:max_chars]
    return clean[: max_chars - 3] + "..."


def wrap_text(text: str, max_chars: int, max_lines: int) -> list[str]:
    """Wrap the first line into at most max_lines rows of max_chars."""
    lines_src = str(text).upper().splitlines()
    clean = " ".join((lines_src[0] if lines_src else "").split())
    if not clean or max_chars <= 0 or max_lines <= 0:
        return []
    words = clean.split()
    lines: list[str] = []
    cur = ""
    for word in words:
        while len(word) > max_chars:
            if cur:
                lines.append(cur)
                cur = ""
            lines.append(word[:max_chars])
            word = word[max_chars:]
        if not word:
            continue
        if not cur:
            cur = word
        elif len(cur) + 1 + len(word) <= max_chars:
            cur += " " + word
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        lines[-1] = (last[: max_chars - 3] + "...") if max_chars > 3 else last[:max_chars]
    return lines


def language_color(lang: str) -> tuple[int, int, int]:
    """Stable colour per language name."""
    if lang in LANGUAGE_COLORS:
        return LANGUAGE_COLORS[lang]
    idx = zlib.crc32(lang.strip().lower().encode("utf-8")) % len(FALLBACK_BOOK_COLORS)
    return FALLBACK_BOOK_COLORS[idx]


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(3))


def _text_color(bg: tuple[int, int, int]) -> tuple[int, int, int]:
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    return WALL_RAMP[0] if lum > 150 else CREAM


def _bayer(x: int, y: int) -> float:
    return (BAYER4[y & 3][x & 3] + 0.5) / 16.0


def _dither_rect(
    img: Image.Image,
    box: tuple[int, int, int, int],
    color: tuple[int, int, int],
    strength: float,
    amount: float = 0.35,
) -> None:
    """Ordered-dither blend a flat colour over a rectangle in place."""
    x0, y0, x1, y1 = box
    px = img.load()
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(WIDTH, x1), min(HEIGHT, y1)
    for y in range(y0, y1):
        for x in range(x0, x1):
            if _bayer(x, y) < strength:
                r, g, b = px[x, y]
                px[x, y] = (
                    int(round(r + (color[0] - r) * amount)),
                    int(round(g + (color[1] - g) * amount)),
                    int(round(b + (color[2] - b) * amount)),
                )


def _dither_shape(
    img: Image.Image,
    box: tuple[int, int, int, int],
    inside,
    color: tuple[int, int, int],
    strength_fn,
    amount: float = 0.35,
) -> None:
    x0, y0, x1, y1 = box
    px = img.load()
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(WIDTH, x1), min(HEIGHT, y1)
    for y in range(y0, y1):
        for x in range(x0, x1):
            if not inside(x, y):
                continue
            s = strength_fn(x, y)
            if s > 0 and _bayer(x, y) < s:
                r, g, b = px[x, y]
                px[x, y] = (
                    int(round(r + (color[0] - r) * amount)),
                    int(round(g + (color[1] - g) * amount)),
                    int(round(b + (color[2] - b) * amount)),
                )


def _point_in_poly(x: int, y: int, poly: list[tuple[int, int]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-9) + xi):
            inside = not inside
        j = i
    return inside


def _draw_cloud(d: ImageDraw.ImageDraw, x: int, y: int, color: tuple[int, int, int]) -> None:
    d.rectangle([x + 3, y, x + 15, y + 2], fill=color)
    d.rectangle([x, y + 2, x + 20, y + 5], fill=color)
    d.rectangle([x + 4, y + 5, x + 17, y + 7], fill=color)


def _sky_palette(phase: str, cat: str, is_day: bool) -> tuple[tuple[int, int, int], ...]:
    if phase == "night" or not is_day:
        top, mid, bot = (0x0E, 0x0B, 0x1E), (0x1A, 0x12, 0x30), (0x2B, 0x1F, 0x3D)
    elif phase == "dawn":
        top, mid, bot = (0x3A, 0x2A, 0x52), (0xB0, 0x70, 0x80), (0xFF, 0xD3, 0x7A)
    elif phase == "dusk":
        top, mid, bot = (0x2B, 0x1F, 0x3D), (0x8A, 0x3E, 0x5E), (0xF2, 0xA6, 0x5A)
    else:
        top, mid, bot = (0x4A, 0x8F, 0xC4), (0x7A, 0xBE, 0xDC), (0xA8, 0xD8, 0xE8)
    if cat in ("rain", "drizzle", "storm"):
        top = _mix(top, (0x3A, 0x3A, 0x50), 0.55)
        mid = _mix(mid, (0x5A, 0x5A, 0x70), 0.55)
        bot = _mix(bot, (0x7A, 0x7A, 0x8A), 0.55)
    elif cat == "cloudy":
        top = _mix(top, (0x5A, 0x5A, 0x70), 0.5)
        mid = _mix(mid, (0x7A, 0x7A, 0x88), 0.5)
        bot = _mix(bot, (0x9A, 0x9A, 0xA6), 0.5)
    elif cat == "fog":
        top = _mix(top, (0x6A, 0x6A, 0x78), 0.6)
        mid = _mix(mid, (0x8A, 0x8A, 0x96), 0.6)
        bot = _mix(bot, (0xAA, 0xAA, 0xB2), 0.6)
    return top, mid, bot


def _draw_skyline(d: ImageDraw.ImageDraw, x0: int, y0: int, x1: int, y1: int, phase: str) -> None:
    far = (0x4A, 0x3D, 0x6B)
    near = (0x24, 0x1A, 0x38)
    # Far layer: hills, distant buildings, Anitkabir colonnade
    d.polygon([(x0, y1), (x0, y1 - 8), (x0 + 14, y1 - 14), (x0 + 28, y1 - 10), (x0 + 42, y1 - 16),
               (x0 + 60, y1 - 12), (x1, y1 - 16), (x1, y1)], fill=far)
    # Anitkabir (far, center-left)
    ax, ab = x0 + 31, y1 - 12
    d.rectangle([ax, ab - 7, ax + 15, ab - 1], fill=far)
    d.rectangle([ax + 1, ab - 9, ax + 14, ab - 7], fill=far)
    for cx in range(ax + 2, ax + 15, 2):
        d.line([(cx, ab - 6), (cx, ab - 1)], fill=(0x2B, 0x1F, 0x3D))
    # Far building blocks
    for i, bh in enumerate((8, 12, 7, 10, 6)):
        bx = x0 + 52 + i * 7
        d.rectangle([bx, y1 - 8 - bh, bx + 5, y1 - 8], fill=far)
    # Near layer: Ankara Castle hill on the left
    d.polygon([(x0, y1), (x0, y1 - 5), (x0 + 10, y1 - 12), (x0 + 22, y1 - 16), (x0 + 34, y1 - 11),
               (x0 + 40, y1 - 5), (x0 + 40, y1)], fill=near)
    # Castle walls and towers
    d.rectangle([x0 + 6, y1 - 24, x0 + 30, y1 - 19], fill=near)
    for bx in range(x0 + 6, x0 + 31, 4):
        d.rectangle([bx, y1 - 26, bx + 1, y1 - 24], fill=near)
    for tx, th in ((x0 + 8, 31), (x0 + 24, 28)):
        d.rectangle([tx, y1 - th, tx + 5, y1 - 18], fill=near)
        d.rectangle([tx - 1, y1 - th - 2, tx + 1, y1 - th], fill=near)
        d.rectangle([tx + 4, y1 - th - 2, tx + 6, y1 - th], fill=near)
        d.point((tx + 2, y1 - th + 4), fill=(0xFF, 0xD3, 0x7A))
    # Near houses with roofs
    for i, (hx, hw, hh) in enumerate(((x0 + 36, 8, 6), (x0 + 45, 7, 8), (x0 + 53, 9, 5), (x0 + 63, 7, 7))):
        hy = y1 - 4 - hh
        d.rectangle([hx, hy, hx + hw, y1 - 2], fill=near)
        d.polygon([(hx - 1, hy), (hx + hw // 2, hy - 4), (hx + hw + 1, hy)], fill=near)
        if (i + (1 if phase in ("night", "dusk") else 0)) % 2 == 0:
            d.point((hx + 3, hy + 3), fill=(0xFF, 0xD3, 0x7A))
    # Atakule tower (near, right)
    tx = x1 - 14
    d.rectangle([tx + 2, y1 - 34, tx + 5, y1], fill=near)
    d.ellipse([tx - 3, y1 - 44, tx + 10, y1 - 32], fill=near)
    d.rectangle([tx + 3, y1 - 51, tx + 4, y1 - 44], fill=near)
    d.rectangle([tx + 2, y1 - 33, tx + 5, y1 - 31], fill=(0xFF, 0xD3, 0x7A))


def _draw_window(
    img: Image.Image,
    d: ImageDraw.ImageDraw,
    frame: int,
    frames: int,
    weather: dict,
    state: dict,
) -> None:
    x0, y0, x1, y1 = 16, 16, 102, 72
    w, h = x1 - x0, y1 - y0
    cat = str(weather.get("category", "clear"))
    is_day = bool(weather.get("is_day", True))
    phase = str(weather.get("phase") or ("day" if is_day else "night"))
    top, mid, bot = _sky_palette(phase, cat, is_day)
    px = img.load()
    for y in range(y0, y1):
        t = (y - y0) / max(1, h - 1)
        if t < 0.5:
            a, b, tt = top, mid, t * 2.0
        else:
            a, b, tt = mid, bot, (t - 0.5) * 2.0
        for x in range(x0, x1):
            px[x, y] = b if tt > _bayer(x, y) else a

    night_like = phase in ("night", "dusk") or not is_day
    if night_like:
        for i in range(16):
            sx = x0 + 3 + (i * 17) % (w - 6)
            sy = y0 + 3 + (i * 11 + i * i) % (h - 34)
            if (i + frame) % 4 == 0:
                continue
            c = LIGHT_RAMP[2] if (i + frame) % 2 == 0 else NIGHT_FILL
            px[sx, sy] = c
            if i % 4 == 0:
                px[sx + 1, sy] = c

    # Sun or crescent moon
    if cat in ("clear", "partly", "drizzle"):
        if is_day:
            sx = 34 if phase == "dawn" else (86 if phase == "day" else 88)
            sy = 58 if phase == "dawn" else (28 if phase == "day" else 52)
            d.ellipse([sx - 6, sy - 6, sx + 6, sy + 6], fill=LIGHT_RAMP[1])
            d.ellipse([sx - 4, sy - 4, sx + 4, sy + 4], fill=LIGHT_RAMP[2])
        else:
            mx, my = 86, 28
            d.ellipse([mx - 6, my - 6, mx + 6, my + 6], fill=(0xE6, 0xE2, 0xC8))
            d.ellipse([mx - 2, my - 7, mx + 8, my + 3], fill=top)

    cloud_col = _mix(LIGHT_RAMP[2] if is_day else NIGHT_FILL, (0x8A, 0x8E, 0xA0), 0.35)
    dark_cloud = _mix(cloud_col, (0x3A, 0x3A, 0x50), 0.5)
    drift = 1 if (frame // 4) % 2 else 0
    if cat == "partly":
        _draw_cloud(d, 28 + drift, 34, cloud_col)
    elif cat == "cloudy":
        _draw_cloud(d, 22 + drift, 26, cloud_col)
        _draw_cloud(d, 56 - drift, 37, dark_cloud)
    elif cat in ("rain", "drizzle", "storm", "snow"):
        _draw_cloud(d, 24 + drift, 22, dark_cloud)
        _draw_cloud(d, 52 - drift, 30, dark_cloud)
        if cat == "drizzle":
            _draw_cloud(d, 40, 36, cloud_col)
    elif cat == "fog":
        _draw_cloud(d, 28, 26, cloud_col)
        for i in range(4):
            yy = 42 + i * 7
            d.rectangle([x0 + 3, yy, x1 - 4, yy + 2], fill=_mix((0xAA, 0xAA, 0xB2), top, 0.25))

    _draw_skyline(d, x0, y0, x1, y1, phase)

    # Snow caps on roofs / sill and frost in the glass corners
    if cat == "snow":
        for hx in (52, 61, 69, 79):
            d.rectangle([hx, y1 - 7, hx + 5, y1 - 6], fill=CREAM)
        for i in range(0, w - 6, 7):
            sw = 4 + (i // 7) % 3
            d.rectangle([x0 + 2 + i, y1 - 2, min(x1 - 2, x0 + 2 + i + sw), y1 - 1], fill=CREAM)
        d.line([(x0 + 2, y1 - 2), (x1 - 3, y1 - 2)], fill=NIGHT_FILL)
    if int(weather.get("temp_c", 0)) < 0:
        frost = _mix(NIGHT_FILL, CREAM, 0.45)
        for cx, cy, sx in ((x0 + 2, y0 + 2, 1), (x1 - 3, y0 + 2, -1), (x0 + 2, y1 - 3, 1), (x1 - 3, y1 - 3, -1)):
            for k in range(4):
                d.point((cx + sx * k, cy), fill=frost)
                d.point((cx, cy + (k if cy < y1 - 10 else -k)), fill=frost)
            d.line([(cx, cy), (cx + sx * 4, cy + (4 if cy < y1 - 10 else -4))], fill=frost)

    # Precipitation (drizzle is shorter and sparser than rain)
    if cat in ("rain", "storm", "drizzle"):
        drops = 14 if cat == "drizzle" else 26
        for i in range(drops):
            rx = x0 + 3 + (i * 13 + frame * 4) % (w - 6)
            ry = y0 + 16 + (i * 17 + frame * 6) % (h - 20)
            if cat == "drizzle":
                px[rx, ry] = NIGHT_FILL
            else:
                d.line([(rx, ry), (rx - 1, min(y1 - 2, ry + 3))], fill=NIGHT_FILL)
    elif cat == "snow":
        for i in range(28):
            sx = x0 + 3 + (i * 11 + (frame // 2)) % (w - 6)
            sy = y0 + 8 + (i * 19 + frame * 2) % (h - 12)
            px[sx, sy] = CREAM
            if i % 3 == 0:
                px[sx + 1, sy] = NIGHT_FILL

    # Lightning bolt on two frames (room flash handled later)
    if cat == "storm" and frame in (2, 10):
        d.line([(72, 36), (66, 48), (73, 48), (67, 61)], fill=LIGHT_RAMP[2], width=2)

    # Mullions and inner frame
    d.rectangle([x0, y0, x1, y1], outline=WALL_RAMP[0], width=2)
    d.rectangle([57, y0 + 1, 60, y1 - 1], fill=WOOD_RAMP[2])
    d.line([(58, y0 + 1), (58, y1 - 1)], fill=WOOD_RAMP[3])
    d.rectangle([x0 + 1, 42, x1 - 1, 45], fill=WOOD_RAMP[2])
    d.line([(x0 + 1, 42), (x1 - 1, 42)], fill=WOOD_RAMP[3])

    # Outer frame, sill, curtains (x=12-20 and 98-106 per Claude)
    d.rectangle([12, 12, 106, 76], outline=WOOD_RAMP[1], width=4)
    d.rectangle([11, 12, 14, 75], fill=WOOD_RAMP[2])
    d.rectangle([104, 12, 107, 75], fill=WOOD_RAMP[0])
    d.rectangle([8, 74, 110, 78], fill=WOOD_RAMP[3])
    d.rectangle([8, 78, 110, 80], fill=SHADOW)
    for cy in range(14, 74, 11):
        d.rectangle([10, cy, 16, cy + 4], fill=WOOD_RAMP[3])
        d.rectangle([100, cy, 106, cy + 4], fill=WOOD_RAMP[3])
    d.rectangle([12, 10, 20, 74], fill=(0x7A, 0x2F, 0x3F))
    d.rectangle([98, 10, 106, 74], fill=(0x7A, 0x2F, 0x3F))
    d.rectangle([20, 10, 21, 74], fill=(0x5A, 0x20, 0x30))
    d.rectangle([97, 10, 98, 74], fill=(0x5A, 0x20, 0x30))
    for cy in range(14, 72, 12):
        d.line([(13, cy), (18, cy + 2)], fill=(0x9C, 0x40, 0x50))
        d.line([(100, cy), (105, cy + 2)], fill=(0x9C, 0x40, 0x50))
    d.line([(10, 9), (108, 9)], fill=WOOD_RAMP[3])
    d.rectangle([9, 8, 11, 11], fill=WOOD_RAMP[2])
    d.rectangle([107, 8, 109, 11], fill=WOOD_RAMP[2])

    # Calendar surprises: flag on national days, small tree around New Year
    date = str(state.get("date", ""))
    md = date[5:10] if len(date) >= 10 else ""
    if md in ("04-23", "10-29"):
        fx, fy = x0 + 6, y0 + 5
        d.rectangle([fx, fy, fx + 13, fy + 8], fill=(0xC8, 0x2E, 0x36))
        d.arc([fx + 2, fy + 1, fx + 8, fy + 7], 270, 90, fill=CREAM)
        d.point((fx + 9, fy + 4), fill=CREAM)
        d.line([(fx, fy), (fx, fy + 14)], fill=CREAM)
    if md >= "12-24" or md == "01-01":
        tx, ty = 24, 60
        for row, half in enumerate((2, 4, 6, 8)):
            d.rectangle([tx - half, ty + row * 2, tx + half, ty + row * 2 + 1], fill=(0x2F, 0x6B, 0x4A))
        d.rectangle([tx - 1, ty - 2, tx + 1, ty - 1], fill=LIGHT_RAMP[1])
        for gx, gy in ((tx - 3, ty + 3), (tx + 2, ty + 5), (tx, ty + 7), (tx - 1, ty + 4)):
            d.point((gx, gy), fill=(0xC8, 0x2E, 0x36) if gx % 2 else LIGHT_RAMP[1])
        d.rectangle([tx - 2, ty + 8, tx + 2, ty + 11], fill=WOOD_RAMP[2])


def _draw_shelf(d: ImageDraw.ImageDraw, state: dict) -> None:
    x0, y0, x1, y1 = 126, 10, 232, 56
    d.rectangle([x0 + 2, y1, x1 - 2, y1 + 2], fill=SHADOW)
    d.rectangle([x0, y0, x1, y1], fill=WALL_RAMP[0])
    d.rectangle([x0, y0, x1, y1], outline=WOOD_RAMP[2], width=2)
    d.line([(x0 + 1, y0 + 1), (x1 - 1, y0 + 1)], fill=WOOD_RAMP[3])
    for by in (30, 54):
        d.rectangle([x0 - 2, by, x1 + 2, by + 2], fill=WOOD_RAMP[2])
        d.line([(x0 - 2, by), (x1 + 2, by)], fill=WOOD_RAMP[3])
        d.rectangle([x0 - 2, by + 2, x1 + 2, by + 3], fill=WOOD_RAMP[0])

    languages = state.get("languages") or []
    sizes = state.get("language_bytes") or {}
    if languages:
        total = sum(int(sizes.get(l, 0)) for l in languages) or len(languages)
        rows = [languages[:3], languages[3:6]]
        bottoms = [30, 54]
        max_h = [16, 19]
        for row_idx, row in enumerate(rows):
            for i, lang in enumerate(row):
                bx = 133 + i * 31
                base = bottoms[row_idx]
                share = (int(sizes.get(lang, 0)) / total) if sizes else (1 / len(languages))
                bh = max(12, min(max_h[row_idx], int(12 + share * 24)))
                top = base - bh
                color = language_color(lang)
                d.rectangle([bx, top, bx + 19, base - 1], fill=color)
                d.rectangle([bx, top, bx + 1, base - 1], fill=_mix(color, LIGHT_RAMP[2], 0.35))
                d.rectangle([bx + 17, top, bx + 19, base - 1], fill=_mix(color, SHADOW, 0.35))
                d.rectangle([bx + 2, top + 2, bx + 16, top + 3], fill=_mix(color, LIGHT_RAMP[2], 0.25))
                label = BOOK_LABELS.get(lang, lang[:2].upper())
                draw_text(d, bx + 2 if len(label) == 3 else bx + 5, base - 9, label, _text_color(color), 1)
        # small plant on the bottom shelf when space allows
        if len(languages) < 6:
            _draw_plant(d, 212, 54, int(state.get("activity", 1)), False)
    else:
        d.rectangle([138, 16, 162, 29], fill=(0x6A, 0x6A, 0x78))
        draw_text(d, 141, 19, "CODE", _text_color((0x6A, 0x6A, 0x78)), 1)


def _draw_plant(d: ImageDraw.ImageDraw, x: int, base_y: int, stage: int, on_sill: bool) -> None:
    stage = max(0, min(3, int(stage)))
    pot_col = WOOD_RAMP[2] if on_sill else (0x96, 0x56, 0x3C)
    d.rectangle([x - 5, base_y - 6, x + 5, base_y], fill=pot_col)
    d.rectangle([x - 6, base_y - 7, x + 6, base_y - 5], fill=_mix(pot_col, LIGHT_RAMP[2], 0.2))
    leaf = (0x3F, 0x7A, 0x4F)
    leaf_hi = LANGUAGE_COLORS["Shell"]
    leaves = 2 + stage
    for k in range(leaves):
        angle = -1.1 + k * (2.2 / max(1, leaves - 1))
        length = 5 + stage + (k % 2)
        lx = x + int(round(angle * length))
        ly = base_y - 7 - int(round(abs(angle) * 2 + length * 0.7))
        d.line([(x, base_y - 7), (lx, ly)], fill=leaf, width=2)
        d.rectangle([lx - 1, ly - 1, lx + 1, ly + 1], fill=leaf_hi if k % 2 == 0 else leaf)


def _draw_desk_base(d: ImageDraw.ImageDraw) -> None:
    # shadow under desk on floor
    d.rectangle([114, 104, 232, 107], fill=SHADOW)
    d.rectangle([112, 94, 232, 97], fill=WOOD_RAMP[3])
    d.rectangle([112, 97, 232, 100], fill=WOOD_RAMP[2])
    d.rectangle([112, 100, 232, 104], fill=WOOD_RAMP[1])
    d.rectangle([116, 104, 120, 143], fill=WOOD_RAMP[1])
    d.rectangle([116, 104, 117, 143], fill=WOOD_RAMP[2])
    d.rectangle([224, 104, 228, 143], fill=WOOD_RAMP[0])
    d.rectangle([224, 104, 225, 143], fill=WOOD_RAMP[1])
    d.rectangle([147, 100, 186, 104], fill=WOOD_RAMP[0])
    d.point((166, 102), fill=LIGHT_RAMP[2])


def _draw_lamp_and_mug(d: ImageDraw.ImageDraw, frame: int, state: dict) -> None:
    # desk lamp on the left edge
    d.rectangle([116, 78, 118, 94], fill=WOOD_RAMP[1])
    d.rectangle([109, 91, 123, 94], fill=WOOD_RAMP[2])
    d.polygon([(109, 78), (123, 78), (128, 66), (104, 66)], fill=LIGHT_RAMP[0])
    d.polygon([(111, 76), (121, 76), (125, 68), (107, 68)], fill=LIGHT_RAMP[1])
    d.rectangle([104, 66, 128, 68], fill=LIGHT_RAMP[2])
    d.rectangle([115, 68, 118, 76], fill=LIGHT_RAMP[2] if (frame // 4) % 2 == 0 else LIGHT_RAMP[1])

    # mug with steam if there was a commit in the last 24h
    mx, my = 125, 86
    d.rectangle([mx, my, mx + 8, my + 7], fill=CREAM)
    d.rectangle([mx + 1, my + 1, mx + 7, my + 2], fill=_mix(CREAM, WOOD_RAMP[1], 0.25))
    d.rectangle([mx + 1, my + 5, mx + 7, my + 6], fill=WOOD_RAMP[2])
    d.rectangle([mx + 8, my + 2, mx + 10, my + 5], outline=CREAM)
    if state.get("recent_commit"):
        for k in range(3):
            phase = (frame + k * 5) % 16
            sy = my - 2 - phase
            if sy < 74:
                continue
            sx = mx + 3 + ((phase // 3 + k) % 3 - 1)
            d.point((sx, sy), fill=_mix(WALL_RAMP[2], LIGHT_RAMP[2], 0.7 - k * 0.12))


def _draw_monitor(d: ImageDraw.ImageDraw, frame: int, state: dict) -> None:
    d.rectangle([176, 92, 186, 94], fill=WALL_RAMP[0])
    d.rectangle([168, 92, 194, 94], fill=WALL_RAMP[0])
    d.rectangle([134, 56, 228, 92], fill=WALL_RAMP[2])
    d.rectangle([134, 56, 228, 92], outline=WALL_RAMP[3], width=2)
    d.rectangle([136, 58, 226, 90], fill=WALL_RAMP[0])
    sx0, sy0, sx1, sy1 = 140, 61, 222, 87
    d.rectangle([sx0, sy0, sx1, sy1], fill=SCREEN_BG)
    d.rectangle([sx0, sy0, sx1, sy1], outline=DARK)

    commits = state.get("commits") or []
    message = ""
    for c in commits:
        if c.get("message"):
            message = str(c["message"])
            break
    lines = wrap_text(message, 13, 3) if message else ["NO COMMITS"]
    for i, line in enumerate(lines[:3]):
        draw_text(d, sx0 + 2, sy0 + 2 + i * 8, line, SCREEN_TEXT, 1)
    # blinking block cursor after the last line
    if (frame // 4) % 2 == 0:
        last = lines[min(len(lines), 3) - 1]
        cx = sx0 + 2 + len(last) * 6 + 1
        cy = sy0 + 2 + (min(len(lines), 3) - 1) * 8
        if cx + 4 <= sx1 - 1:
            d.rectangle([cx, cy, cx + 4, cy + 6], fill=SCREEN_TEXT)
        else:
            d.rectangle([sx1 - 8, sy1 - 8, sx1 - 4, sy1 - 2], fill=SCREEN_TEXT)
    d.point((223, 89), fill=LANGUAGE_COLORS["Shell"] if frame % 8 else (0xC8, 0x2E, 0x36))


def _draw_rug_and_cat(d: ImageDraw.ImageDraw, frame: int, frames: int, state: dict) -> None:
    # trapezoid rug
    rug = [(30, 116), (114, 116), (130, 146), (14, 146)]
    d.polygon(rug, fill=(0x6E, 0x26, 0x36), outline=(0x96, 0x3A, 0x46))
    inner = [(36, 120), (108, 120), (121, 142), (23, 142)]
    d.polygon(inner, outline=(0x96, 0x3A, 0x46))
    for gx in range(40, 106, 13):
        gy = 128 + (gx // 13 % 3) * 3
        d.line([(gx, gy), (gx + 5, gy + 2), (gx, gy + 4)], fill=(0x9C, 0x40, 0x50))
    # contact shadow under the cat
    d.ellipse([46, 130, 100, 141], fill=SHADOW)

    breath = 1 if frame < 8 else 0
    tail_dy = 1 if 10 <= frame <= 13 else 0
    ear_twitch = 1 if frame == 5 else 0
    orange = (0xE0, 0x96, 0x54)
    orange_dark = (0xB0, 0x66, 0x36)
    cream = (0xF4, 0xD6, 0xAC)
    # tail behind body
    d.line([(90, 134), (99, 136 + tail_dy), (104, 132 + tail_dy)], fill=orange_dark, width=4)
    d.line([(91, 133), (99, 135 + tail_dy), (103, 131 + tail_dy)], fill=orange, width=2)
    # body
    d.ellipse([54, 120 - breath, 96, 136], fill=orange, outline=orange_dark)
    d.ellipse([64, 128, 88, 136], fill=cream)
    for sx in (64, 72, 80):
        d.line([(sx, 121 - breath), (sx, 125 - breath)], fill=orange_dark, width=2)
    # head + ears
    hx0, hy0 = 44, 118
    ear_l = (hx0 + 9, hy0 - 2 - ear_twitch)
    d.polygon([(hx0 + 4, hy0 + 6), ear_l, (hx0 + 14, hy0 + 6)], fill=orange, outline=orange_dark)
    d.polygon([(hx0 + 14, hy0 + 6), (hx0 + 19, hy0 - 2), (hx0 + 24, hy0 + 6)], fill=orange, outline=orange_dark)
    d.polygon([(hx0 + 7, hy0 + 5), (hx0 + 9, hy0 + 1 - ear_twitch), (hx0 + 11, hy0 + 5)], fill=(0xE6, 0x8C, 0x96))
    d.polygon([(hx0 + 17, hy0 + 5), (hx0 + 19, hy0 + 1), (hx0 + 21, hy0 + 5)], fill=(0xE6, 0x8C, 0x96))
    d.ellipse([hx0 + 2, hy0 + 5, hx0 + 26, hy0 + 23], fill=orange, outline=orange_dark)
    # eyes: one opens when there was a recent commit
    if state.get("recent_commit"):
        d.rectangle([hx0 + 8, hy0 + 12, hx0 + 11, hy0 + 14], fill=LIGHT_RAMP[1])
        d.point((hx0 + 10, hy0 + 13), fill=DARK)
        d.line([(hx0 + 16, hy0 + 14), (hx0 + 20, hy0 + 13)], fill=DARK, width=1)
    else:
        d.line([(hx0 + 8, hy0 + 13), (hx0 + 12, hy0 + 14)], fill=DARK, width=1)
        d.line([(hx0 + 16, hy0 + 14), (hx0 + 20, hy0 + 13)], fill=DARK, width=1)
    d.rectangle([hx0 + 14, hy0 + 16, hx0 + 15, hy0 + 17], fill=(0xD2, 0x6E, 0x78))
    d.line([(hx0 + 1, hy0 + 16), (hx0 + 6, hy0 + 17)], fill=CREAM, width=1)
    d.line([(hx0 + 22, hy0 + 16), (hx0 + 27, hy0 + 15)], fill=CREAM, width=1)
    # 1px orange rim light on lamp-facing (right) side
    d.line([(94, 125), (96, 129), (95, 133)], fill=LIGHT_RAMP[1])
    d.point((hx0 + 25, hy0 + 11), fill=LIGHT_RAMP[1])
    d.point((hx0 + 25, hy0 + 10), fill=LIGHT_RAMP[1])
    # Three Zs with one-third phase offset, rising diagonally and shrinking
    offset = max(1, frames // 3)
    for k in range(3):
        age = (frame + k * offset) % frames
        t = age / max(1, frames - 1)
        zx = 64 + int(round(t * 22))
        zy = 114 - int(round(t * 24))
        if zy < 88 or zx > 88:
            continue
        scale = 2 if t < 0.4 else 1
        fade = _mix(WALL_RAMP[1], LIGHT_RAMP[2], 0.75 - 0.2 * k)
        draw_text(d, zx, zy, "Z", fade, scale)


def _draw_wall_floor(img: Image.Image, d: ImageDraw.ImageDraw) -> None:
    d.rectangle([0, 0, WIDTH, 103], fill=WALL_RAMP[1])
    # dithered wall bands: darker top, lighter toward lamp height
    for y in range(0, 104):
        if y < 42:
            strength = 0.35 * (1 - y / 42)
            col = WALL_RAMP[0]
        else:
            strength = min(0.35, (y - 42) / 61 * 0.35)
            col = WALL_RAMP[2]
        for x in range(WIDTH):
            if _bayer(x, y) < strength:
                px = img.load()[x, y]
                img.putpixel((x, y), _mix(px, col, 0.4))
    # baseboard y=104-107
    d.rectangle([0, 104, WIDTH, 107], fill=WOOD_RAMP[1])
    d.line([(0, 104), (WIDTH, 104)], fill=WOOD_RAMP[2])
    d.line([(0, 107), (WIDTH, 107)], fill=SHADOW)
    # floor
    d.rectangle([0, 108, WIDTH, HEIGHT], fill=FLOOR)
    _dither_rect(img, (0, 108, WIDTH, HEIGHT), WOOD_RAMP[1], 0.16, 0.3)
    # perspective plank seams toward vanishing point (120, 60)
    for y in (112, 118, 126, 136, 149):
        d.line([(0, y), (WIDTH, y)], fill=WOOD_RAMP[0])
        d.line([(0, y + 1), (WIDTH, y + 1)], fill=_mix(WOOD_RAMP[0], SHADOW, 0.4))
    for xb in range(-40, 300, 42):
        dy_top = 108
        xt = 120 + (xb - 120) * (dy_top - 60) / 90
        d.line([(xt, dy_top), (xb, 150)], fill=WOOD_RAMP[0])


def _apply_lighting(img: Image.Image, state: dict, frame: int) -> None:
    weather = state.get("weather") or {}
    phase = str(weather.get("phase") or ("day" if weather.get("is_day", True) else "night"))
    cat = str(weather.get("category", "clear"))
    # window beam on the floor: top (30,110)-(90,110), bottom (48,142)-(122,142)
    beam = [(30, 110), (90, 110), (122, 142), (48, 142)]
    beam_col = NIGHT_FILL if phase == "night" else LIGHT_RAMP[1]
    _dither_shape(
        img,
        (30, 110, 122, 142),
        lambda x, y: _point_in_poly(x, y, beam),
        beam_col,
        lambda x, y: 0.24,
        amount=0.32,
    )
    # lamp pool: two rings (~22 and ~38 px)
    cx, cy = 126, 94
    def inside_lamp(x: int, y: int) -> bool:
        if 10 <= x <= 110 and 10 <= y <= 82:
            return False
        dx, dy = x - cx, y - cy
        return (dx * dx + dy * dy) <= 38 * 38

    def lamp_strength(x: int, y: int) -> float:
        dx, dy = x - cx, y - cy
        d2 = dx * dx + dy * dy
        if d2 <= 22 * 22:
            return 0.55
        return 0.24

    _dither_shape(img, (cx - 38, cy - 38, cx + 38, cy + 38), inside_lamp, LIGHT_RAMP[0], lamp_strength, amount=0.32)
    # storm flash lights the room on two frames
    if cat == "storm" and frame in (2, 10):
        _dither_rect(img, (0, 0, WIDTH, HEIGHT), LIGHT_RAMP[2], 0.2, 0.25)


def _draw_string_lights(d: ImageDraw.ImageDraw, frame: int) -> None:
    d.line([(0, 5), (WIDTH, 5)], fill=WALL_RAMP[0])
    for i, x in enumerate(range(9, WIDTH, 17)):
        on = (i + frame // 4) % 3 != 0
        color = LIGHT_RAMP[1] if on else WOOD_RAMP[2]
        d.rectangle([x, 6, x + 2, 9], fill=color)
        if on:
            d.point((x + 1, 10), fill=_mix(WALL_RAMP[1], LIGHT_RAMP[1], 0.5))


def render_frame(state: dict, frame: int, frames: int = FRAME_COUNT) -> Image.Image:
    """Render one logical 240x150 frame of the room."""
    frames = max(1, int(frames))
    frame = int(frame) % frames
    img = Image.new("RGB", (WIDTH, HEIGHT), WALL)
    d = ImageDraw.Draw(img)

    weather = state.get("weather") or {
        "temp_c": 0,
        "category": "clear",
        "is_day": True,
        "phase": "day",
    }
    city = str(state.get("city", "Ankara"))

    _draw_wall_floor(img, d)
    _draw_string_lights(d, frame)
    _draw_window(img, d, frame, frames, weather, state)
    _draw_shelf(d, state)
    _draw_desk_base(d)
    _draw_lamp_and_mug(d, frame, state)
    _draw_rug_and_cat(d, frame, frames, state)
    _apply_lighting(img, state, frame)
    _draw_monitor(d, frame, state)

    # windowsill plant grows with the commit streak (activity level)
    _draw_plant(d, 93, 74, int(state.get("activity", 1)), True)

    temp = int(weather.get("temp_c", 0))
    draw_text(d, 22, 84, f"{city.upper()} {temp}°C", LIGHT_RAMP[2], 1)
    return img


def render_gif(
    state: dict,
    out_path: str | Path,
    frames: int = FRAME_COUNT,
    scale: int = SCALE,
) -> Path:
    """Render the animation and write a looping GIF with one shared palette."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames = max(1, int(frames))
    scale = max(1, int(scale))
    logical = [render_frame(state, i, frames) for i in range(frames)]
    # single palette for every frame, per Claude
    sheet = Image.new("RGB", (WIDTH, HEIGHT * len(logical)))
    for i, f in enumerate(logical):
        sheet.paste(f, (0, i * HEIGHT))
    pal = sheet.quantize(colors=64, dither=Image.Dither.NONE)
    size = (WIDTH * scale, HEIGHT * scale)
    rendered = []
    for f in logical:
        q = f.quantize(palette=pal, dither=Image.Dither.NONE)
        if scale != 1:
            q = q.resize(size, Image.Resampling.NEAREST)
        rendered.append(q)
    rendered[0].save(
        out,
        save_all=True,
        append_images=rendered[1:],
        duration=FRAME_MS,
        loop=0,
        disposal=1,
        optimize=True,
    )
    return out


sample_state = {
    "city": "Ankara",
    "weather": {
        "temp_c": -1,
        "category": "partly",
        "is_day": False,
        "phase": "night",
        "sunrise": None,
        "sunset": None,
    },
    "commits": [
        {"message": "Add pixel art room renderer", "sha": "a1", "repo": "hereticloner", "date": "2026-12-31T09:00:00Z"},
        {"message": "Fix weather fallback for Ankara", "sha": "b2", "repo": "hereticloner", "date": "2026-12-30T18:20:00Z"},
        {"message": "Improve language bookshelf layout", "sha": "c3", "repo": "hereticloner", "date": "2026-12-30T12:10:00Z"},
        {"message": "Update README with room image", "sha": "d4", "repo": "hereticloner", "date": "2026-12-29T20:05:00Z"},
    ],
    "languages": ["Python", "JavaScript", "Vue", "CSS", "Shell", "Dockerfile"],
    "language_bytes": {"Python": 3500, "JavaScript": 1200, "Vue": 900, "CSS": 700, "Shell": 400, "Dockerfile": 300},
    "date": "2026-12-31",
    "recent_commit": True,
    "activity": 2,
}
