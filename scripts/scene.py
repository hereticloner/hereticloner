"""Procedural pixel-art room rendered to an animated GIF."""
from __future__ import annotations

import math
import zlib
from pathlib import Path

from PIL import Image, ImageDraw

from .pixel_font import draw_text

WIDTH = 240
HEIGHT = 150
SCALE = 3
FRAME_COUNT = 12
FRAME_MS = 140

WALL = (36, 31, 49)
WALL_STRIPE = (33, 28, 45)
FLOOR = (52, 36, 34)
FLOOR_LINE = (43, 29, 28)
BASEBOARD = (70, 50, 45)
WOOD = (88, 60, 46)
WOOD_LIGHT = (116, 80, 58)
WOOD_DARK = (62, 42, 34)
CREAM = (226, 218, 204)
DARK = (22, 18, 28)

LANGUAGE_COLORS = {
    "Python": (74, 132, 190),
    "JavaScript": (228, 200, 70),
    "TypeScript": (62, 130, 196),
    "HTML": (220, 100, 64),
    "CSS": (120, 100, 200),
    "C": (120, 130, 150),
    "C++": (190, 86, 120),
    "C#": (120, 170, 90),
    "Rust": (200, 104, 60),
    "Go": (86, 190, 214),
    "Java": (200, 130, 70),
    "Shell": (120, 190, 110),
    "Markdown": (150, 150, 170),
    "Dockerfile": (90, 150, 220),
    "Ruby": (200, 70, 70),
    "PHP": (130, 130, 180),
}
FALLBACK_BOOK_COLORS = [
    (190, 96, 96),
    (110, 170, 130),
    (200, 160, 90),
    (120, 130, 190),
    (180, 110, 170),
    (100, 170, 170),
]


def truncate(text: str, max_chars: int) -> str:
    """Uppercase first line, shortened with three dots when too long."""
    clean = " ".join(str(text).upper().splitlines()[0].split())
    if max_chars <= 0:
        return ""
    if len(clean) <= max_chars:
        return clean
    if max_chars <= 3:
        return clean[:max_chars]
    return clean[: max_chars - 3] + "..."


def language_color(lang: str) -> tuple[int, int, int]:
    """Stable colour per language name."""
    if lang in LANGUAGE_COLORS:
        return LANGUAGE_COLORS[lang]
    idx = zlib.crc32(lang.strip().lower().encode("utf-8")) % len(FALLBACK_BOOK_COLORS)
    return FALLBACK_BOOK_COLORS[idx]


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _text_color(bg: tuple[int, int, int]) -> tuple[int, int, int]:
    lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]
    return DARK if lum > 150 else CREAM


def _draw_stars(d: ImageDraw.ImageDraw, x0: int, y0: int, w: int, h: int, frame: int) -> None:
    for i in range(14):
        sx = x0 + 3 + (i * 17) % (w - 6)
        sy = y0 + 3 + (i * 11 + i * i) % (h - 26)
        if (i + frame) % 4 == 0:
            continue
        c = (236, 232, 196) if (i + frame) % 2 == 0 else (190, 194, 220)
        d.point((sx, sy), fill=c)
        if i % 4 == 0:
            d.point((sx - 1, sy), fill=c)
            d.point((sx + 1, sy), fill=c)


def _draw_cloud(d: ImageDraw.ImageDraw, x: int, y: int, color: tuple[int, int, int]) -> None:
    d.rectangle([x + 3, y, x + 15, y + 2], fill=color)
    d.rectangle([x, y + 2, x + 20, y + 5], fill=color)
    d.rectangle([x + 4, y + 5, x + 17, y + 7], fill=color)


def _draw_window(d: ImageDraw.ImageDraw, frame: int, frames: int, weather: dict) -> None:
    x0, y0, x1, y1 = 16, 16, 102, 72
    w, h = x1 - x0, y1 - y0
    cat = weather.get("category", "clear")
    is_day = bool(weather.get("is_day", True))

    top = (74, 140, 200) if is_day else (10, 14, 36)
    bottom = (158, 206, 232) if is_day else (28, 36, 72)
    if cat in ("rain", "storm"):
        top = _mix(top, (70, 78, 94), 0.55)
        bottom = _mix(bottom, (100, 108, 124), 0.55)
    elif cat == "cloudy":
        top = _mix(top, (120, 130, 146), 0.5)
        bottom = _mix(bottom, (156, 164, 176), 0.5)
    elif cat == "fog":
        top = _mix(top, (150, 156, 166), 0.6)
        bottom = _mix(bottom, (182, 186, 192), 0.6)

    for y in range(y0, y1):
        t = (y - y0) / max(1, h - 1)
        d.line([(x0, y), (x1, y)], fill=_mix(top, bottom, t))

    if not is_day:
        _draw_stars(d, x0, y0, w, h, frame)

    # Sun or moon
    if is_day and cat in ("clear", "partly"):
        sx, sy = 86, 29
        d.ellipse([sx - 6, sy - 6, sx + 6, sy + 6], fill=(255, 216, 122))
        d.ellipse([sx - 4, sy - 4, sx + 4, sy + 4], fill=(255, 238, 176))
    elif not is_day and cat in ("clear", "partly"):
        mx, my = 86, 29
        d.ellipse([mx - 6, my - 6, mx + 6, my + 6], fill=(232, 226, 190))
        d.ellipse([mx - 2, my - 7, mx + 8, my + 3], fill=_mix(top, bottom, 0.25))
        d.point((mx - 3, my + 1), fill=(206, 200, 168))
        d.point((mx - 2, my - 1), fill=(206, 200, 168))

    cloud_col = (204, 208, 220) if is_day else (96, 104, 128)
    dark_cloud = _mix(cloud_col, (70, 74, 86), 0.55)
    drift = (frame // 4) % 2
    if cat == "partly":
        _draw_cloud(d, 28 + drift, 33, cloud_col)
    elif cat == "cloudy":
        _draw_cloud(d, 22 + drift, 26, cloud_col)
        _draw_cloud(d, 56 - drift, 38, dark_cloud)
    elif cat in ("rain", "storm", "snow"):
        _draw_cloud(d, 26 + drift, 24, dark_cloud)
        _draw_cloud(d, 52 - drift, 32, dark_cloud)
    elif cat == "fog":
        _draw_cloud(d, 28, 28, cloud_col)
        for i in range(3):
            yy = 46 + i * 7
            d.rectangle([x0 + 4, yy, x1 - 6, yy + 2], fill=(170, 176, 184))

    # City skyline along the bottom of the window
    skyline = (54, 72, 104) if is_day else (14, 18, 38)
    heights = [10, 16, 8, 14, 20, 11, 17, 9, 13, 18]
    bx = x0 + 1
    for i, bh in enumerate(heights):
        bw = 8
        by = y1 - bh
        d.rectangle([bx, by, bx + bw - 1, y1], fill=skyline)
        if i % 3 == 0:
            d.rectangle([bx, by - 2, bx + 1, by], fill=skyline)
        # lit windows
        for wy in range(by + 3, y1 - 2, 4):
            for wx in (bx + 2, bx + 5):
                lit = (wx + wy + i) % 5 == 0
                if lit:
                    d.point((wx, wy), fill=(238, 206, 120) if not is_day else (210, 220, 230))
        bx += 9
        if bx > x1 - 8:
            break

    # Precipitation particles
    if cat in ("rain", "storm"):
        for i in range(22):
            rx = x0 + 3 + (i * 13 + frame * 4) % (w - 6)
            ry = y0 + 20 + (i * 17 + frame * 6) % (h - 22)
            d.line([(rx, ry), (rx - 1, ry + 3)], fill=(142, 190, 232))
    elif cat == "snow":
        for i in range(22):
            sx = x0 + 3 + (i * 11) % (w - 6)
            sy = y0 + 12 + (i * 19 + frame * 3) % (h - 16)
            d.point((sx, sy), fill=(240, 244, 252))
            if i % 3 == 0:
                d.point((sx + 1, sy), fill=(212, 222, 240))
                d.point((sx, sy + 1), fill=(212, 222, 240))

    # Lightning for storms
    if cat == "storm" and frame % 4 == 2:
        bolt = [(72, 35), (66, 47), (73, 47), (67, 60)]
        d.line(bolt, fill=(255, 248, 170), width=2)
        d.rectangle([x0, y0, x1, y1], outline=(250, 250, 220))

    # Mullions and inner frame
    d.rectangle([x0, y0, x1, y1], outline=(28, 22, 30), width=2)
    d.rectangle([57, y0 + 1, 60, y1 - 1], fill=WOOD)
    d.rectangle([x0 + 1, 42, x1 - 1, 45], fill=WOOD)
    # Window outer frame + sill
    d.rectangle([12, 12, 106, 76], outline=WOOD, width=4)
    d.rectangle([8, 74, 110, 78], fill=WOOD_LIGHT)
    d.rectangle([8, 78, 110, 80], fill=WOOD_DARK)
    # Curtains
    d.rectangle([10, 10, 17, 74], fill=(112, 46, 60))
    d.rectangle([101, 10, 108, 74], fill=(112, 46, 60))
    for cy in range(14, 72, 10):
        d.rectangle([11, cy, 15, cy + 3], fill=(138, 60, 74))
        d.rectangle([103, cy, 107, cy + 3], fill=(138, 60, 74))


def _draw_shelf(d: ImageDraw.ImageDraw, languages: list[str]) -> None:
    x0, y0, x1, y1 = 126, 10, 232, 56
    d.rectangle([x0, y0, x1, y1], fill=(48, 34, 34))
    d.rectangle([x0, y0, x1, y1], outline=WOOD, width=2)
    for by in (30, 54):
        d.rectangle([x0 - 2, by, x1 + 2, by + 2], fill=WOOD_LIGHT)
        d.rectangle([x0 - 2, by + 2, x1 + 2, by + 3], fill=WOOD_DARK)

    rows = [languages[:3], languages[3:6]]
    bottoms = [30, 54]
    for row_idx, row in enumerate(rows):
        if not row:
            continue
        for i, lang in enumerate(row):
            bx = 133 + i * 31
            base = bottoms[row_idx]
            heights = [15, 12, 17, 13, 16, 14]
            bh = heights[(row_idx * 3 + i) % len(heights)]
            top = base - bh
            color = language_color(lang)
            d.rectangle([bx, top, bx + 19, base - 1], fill=color)
            d.rectangle([bx, top, bx + 1, base - 1], fill=_mix(color, (255, 255, 255), 0.35))
            d.rectangle([bx + 17, top, bx + 19, base - 1], fill=_mix(color, (0, 0, 0), 0.3))
            d.rectangle([bx + 2, top + 2, bx + 16, top + 3], fill=_mix(color, (255, 255, 255), 0.2))
            label = lang[:2].upper()
            draw_text(d, bx + 5, base - 9, label, _text_color(color), 1)

    # Decorative plant on the lower shelf when there is room
    if len(languages) < 6:
        px = 208
        d.rectangle([px + 3, 46, px + 15, 54], fill=(150, 86, 60))
        d.rectangle([px + 1, 44, px + 17, 47], fill=(178, 104, 70))
        for lx, ly in ((px + 8, 38), (px + 4, 41), (px + 12, 41), (px + 6, 35), (px + 11, 36)):
            d.line([(px + 9, 44), (lx, ly)], fill=(76, 138, 86), width=2)
            d.rectangle([lx - 1, ly - 1, lx + 2, ly + 1], fill=(96, 164, 96))

    # A clock above the shelf? small framed piece on the wall top-left of shelf already covered.
    # Tiny trailing plant in the corner of top shelf if empty
    if not languages:
        d.rectangle([140, 18, 158, 29], fill=(112, 112, 124))
        draw_text(d, 143, 21, "NO", (226, 218, 204), 1)


def _draw_lamp(d: ImageDraw.ImageDraw, frame: int) -> None:
    # Desk lamp on the left end of the desk
    d.rectangle([119, 80, 121, 94], fill=(70, 66, 82))
    d.rectangle([112, 90, 128, 93], fill=(58, 54, 70))
    flicker = (frame // 3) % 2
    shade = (238, 178, 96) if not flicker else (226, 164, 84)
    d.polygon([(112, 80), (128, 80), (132, 68), (108, 68)], fill=shade)
    d.rectangle([108, 68, 132, 70], fill=_mix(shade, (255, 255, 255), 0.25))
    # Warm light under the shade
    for i, yy in enumerate(range(81, 94, 4)):
        half = 10 + i * 4
        d.line([(120 - half, yy), (120 + half, yy)], fill=_mix(WALL, (255, 196, 120), 0.14 + i * 0.04))


def _draw_desk_and_monitor(
    d: ImageDraw.ImageDraw, frame: int, frames: int, commits: list[dict]
) -> None:
    d.rectangle([112, 94, 232, 100], fill=WOOD_LIGHT)
    d.rectangle([112, 100, 232, 106], fill=WOOD_DARK)
    d.rectangle([116, 106, 120, 143], fill=(64, 42, 34))
    d.rectangle([224, 106, 228, 143], fill=(64, 42, 34))
    d.rectangle([150, 100, 186, 106], fill=(94, 62, 46))
    d.point((166, 103), fill=(210, 180, 120))

    # Monitor
    d.rectangle([176, 92, 186, 94], fill=(40, 38, 50))
    d.rectangle([168, 92, 194, 94], fill=(34, 32, 44))
    d.rectangle([134, 56, 228, 92], fill=(42, 40, 54))
    d.rectangle([136, 58, 226, 90], fill=(24, 24, 34))
    sx0, sy0, sx1, sy1 = 140, 61, 222, 87
    d.rectangle([sx0, sy0, sx1, sy1], fill=(12, 22, 28))
    d.rectangle([sx0, sy0, sx1, sy1], outline=(8, 14, 18))

    messages = [truncate(c.get("message", ""), 13) for c in commits if c.get("message")]
    messages = [m for m in messages if m]
    if not messages:
        messages = ["NO RECENT COMMITS"]
    lines = messages[:4]
    line_h = 9
    offset = (frame * line_h) // max(1, frames)
    text_col = (132, 232, 172)
    # Draw a looped copy so the scroll wraps smoothly
    for i, line in enumerate(lines + [lines[0]]):
        ly = sy0 + 2 + i * line_h - offset
        if ly < sy0 + 1 or ly + 7 > sy1 - 1:
            continue
        prefix = "> " if i == 0 else "  "
        draw_text(d, sx0 + 3, ly, prefix + line, text_col, 1)
    # Cursor blink
    if frame % 2 == 0:
        d.rectangle([sx1 - 8, sy1 - 8, sx1 - 5, sy1 - 3], fill=text_col)
    # Power LED
    d.point((223, 89), fill=(110, 230, 140) if frame % 4 else (220, 90, 80))


def _draw_rug_and_cat(d: ImageDraw.ImageDraw, frame: int, frames: int) -> None:
    d.rounded_rectangle([24, 112, 114, 145], radius=10, fill=(92, 42, 54), outline=(134, 64, 76), width=2)
    d.rounded_rectangle([34, 118, 104, 140], radius=7, outline=(116, 52, 66), width=1)
    for gx in range(44, 100, 14):
        d.rectangle([gx, 126, gx + 5, 129], fill=(116, 52, 66))

    breath = 1 if (frame // 3) % 2 == 0 else 0
    orange = (224, 150, 84)
    orange_dark = (176, 102, 54)
    cream = (244, 214, 172)
    # Tail behind the body
    tail_dy = 1 if (frame // 2) % 2 == 0 else 0
    d.line([(90, 134), (99, 136 + tail_dy), (104, 132 + tail_dy)], fill=orange_dark, width=4)
    d.line([(91, 133), (99, 135 + tail_dy), (103, 131 + tail_dy)], fill=orange, width=2)
    # Body (curled, breathing)
    d.ellipse([54, 120 - breath, 96, 136], fill=orange, outline=orange_dark)
    d.ellipse([64, 128, 88, 136], fill=cream)
    for sx in (64, 72, 80):
        d.line([(sx, 121 - breath), (sx, 125 - breath)], fill=orange_dark, width=2)
    # Head
    hx0, hy0 = 44, 118
    d.polygon([(hx0 + 4, hy0 + 6), (hx0 + 9, hy0 - 2), (hx0 + 14, hy0 + 6)], fill=orange, outline=orange_dark)
    d.polygon([(hx0 + 14, hy0 + 6), (hx0 + 19, hy0 - 2), (hx0 + 24, hy0 + 6)], fill=orange, outline=orange_dark)
    d.polygon([(hx0 + 7, hy0 + 5), (hx0 + 9, hy0 + 1), (hx0 + 11, hy0 + 5)], fill=(230, 140, 150))
    d.polygon([(hx0 + 17, hy0 + 5), (hx0 + 19, hy0 + 1), (hx0 + 21, hy0 + 5)], fill=(230, 140, 150))
    d.ellipse([hx0 + 2, hy0 + 5, hx0 + 26, hy0 + 23], fill=orange, outline=orange_dark)
    # Closed eyes, nose and whiskers
    d.line([(hx0 + 8, hy0 + 13), (hx0 + 12, hy0 + 14)], fill=DARK, width=1)
    d.line([(hx0 + 16, hy0 + 14), (hx0 + 20, hy0 + 13)], fill=DARK, width=1)
    d.rectangle([hx0 + 14, hy0 + 16, hx0 + 15, hy0 + 17], fill=(210, 110, 120))
    d.line([(hx0 + 1, hy0 + 16), (hx0 + 6, hy0 + 17)], fill=CREAM, width=1)
    d.line([(hx0 + 22, hy0 + 16), (hx0 + 27, hy0 + 15)], fill=CREAM, width=1)
    # Zzz floating up
    for k in range(3):
        age = (frame + k * 4) % 12
        zx = 70 + age
        zy = 114 - age
        if zy < 96 or zx > 92:
            continue
        fade = _mix(WALL, CREAM, 0.35 + 0.2 * k)
        draw_text(d, zx, zy, "Z", fade, 1)


def _draw_wall_and_lights(d: ImageDraw.ImageDraw, frame: int) -> None:
    d.rectangle([0, 0, WIDTH, 101], fill=WALL)
    for x in range(0, WIDTH, 16):
        d.rectangle([x, 0, x + 1, 101], fill=WALL_STRIPE)
    d.rectangle([0, 100, WIDTH, 105], fill=BASEBOARD)
    d.rectangle([0, 105, WIDTH, HEIGHT], fill=FLOOR)
    for y in (116, 128, 140):
        d.line([(0, y), (WIDTH, y)], fill=FLOOR_LINE)
    for x in range(0, WIDTH, 32):
        d.line([(x, 105), (x + 10, 150)], fill=FLOOR_LINE)
    # String lights near the ceiling
    d.line([(0, 6), (WIDTH, 6)], fill=(22, 18, 28))
    for i, x in enumerate(range(10, WIDTH, 18)):
        on = (i + frame // 3) % 3 != 0
        color = (255, 196, 98) if on else (120, 92, 64)
        d.rectangle([x, 7, x + 2, 10], fill=color)
        if on:
            d.point((x + 1, 11), fill=_mix(WALL, (255, 200, 110), 0.4))


def render_frame(state: dict, frame: int, frames: int = FRAME_COUNT) -> Image.Image:
    """Render one logical 240x150 frame of the room."""
    frames = max(1, int(frames))
    frame = int(frame) % frames
    img = Image.new("RGB", (WIDTH, HEIGHT), WALL)
    d = ImageDraw.Draw(img)

    weather = state.get("weather") or {"temp_c": 0, "category": "clear", "is_day": True}
    commits = state.get("commits") or []
    languages = state.get("languages") or []
    city = str(state.get("city", "Ankara"))

    _draw_wall_and_lights(d, frame)
    _draw_window(d, frame, frames, weather)
    _draw_shelf(d, languages)
    _draw_lamp(d, frame)
    _draw_desk_and_monitor(d, frame, frames, commits)
    _draw_rug_and_cat(d, frame, frames)

    temp = int(weather.get("temp_c", 0))
    label = f"{city.upper()} {temp}C"
    draw_text(d, 22, 84, label, CREAM, 1)
    # Weather tag on the wall
    tag = str(weather.get("category", "clear")).upper()
    draw_text(d, 144, 102, tag, (190, 182, 170), 1)
    return img


def render_gif(
    state: dict,
    out_path: str | Path,
    frames: int = FRAME_COUNT,
    scale: int = SCALE,
) -> Path:
    """Render the animation and write it as a looping GIF."""
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames = max(1, int(frames))
    scale = max(1, int(scale))
    size = (WIDTH * scale, HEIGHT * scale)
    rendered = []
    for i in range(frames):
        logical = render_frame(state, i, frames)
        hi = logical.resize(size, Image.NEAREST)
        rendered.append(hi.convert("P", palette=Image.Palette.ADAPTIVE, colors=64))
    rendered[0].save(
        out,
        save_all=True,
        append_images=rendered[1:],
        duration=FRAME_MS,
        loop=0,
        disposal=2,
        optimize=True,
    )
    return out


sample_state = {
    "city": "Ankara",
    "weather": {"temp_c": -1, "category": "partly", "is_day": False},
    "commits": [
        {"message": "Add pixel art room renderer", "sha": "a1", "repo": "hereticloner", "date": "2026-12-31T09:00:00Z"},
        {"message": "Fix weather fallback for Ankara", "sha": "b2", "repo": "hereticloner", "date": "2026-12-30T18:20:00Z"},
        {"message": "Improve language bookshelf layout", "sha": "c3", "repo": "hereticloner", "date": "2026-12-30T12:10:00Z"},
        {"message": "Update README with room image", "sha": "d4", "repo": "hereticloner", "date": "2026-12-29T20:05:00Z"},
    ],
    "languages": ["Python", "JavaScript", "TypeScript", "HTML", "Shell", "Rust"],
}
