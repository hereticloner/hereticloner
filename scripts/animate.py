"""Animate the chosen rainy pixel-room image into a looping GIF.

Adds moving rain on the window, scrolling commit text on the monitor,
twinkling string lights, animated mug steam and floating Z letters.
"""
from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.data import DataError, fetch_github_data
    from scripts.pixel_font import draw_text
else:
    from .data import DataError, fetch_github_data
    from .pixel_font import draw_text

FRAME_COUNT = 16
FRAME_MS = 150
SCREEN_BOX = (955, 330, 1065, 424)
SCREEN_BG = (24, 41, 33)
SCREEN_TEXT = (142, 214, 152)
WALL = (67, 50, 88)
CREAM = (235, 220, 186)
LIGHT_RAIN = (140, 176, 200)
BRIGHT_RAIN = (170, 200, 220)
STEAM_COLS = [(150, 135, 174), (120, 104, 148), (180, 164, 200)]

SAMPLE_COMMITS = [
    {"message": "feat(play): a visible play button on every song row"},
    {"message": "fix weather fallback for Ankara"},
    {"message": "improve language bookshelf layout"},
]


def _wrap_text(text: str, max_chars: int, max_lines: int = 3) -> list[str]:
    clean = " ".join(str(text).upper().splitlines()[0].split()) if str(text).strip() else ""
    if not clean:
        return []
    lines: list[str] = []
    cur = ""
    for word in clean.split():
        if len(word) > max_chars:
            if cur:
                lines.append(cur)
                cur = ""
            while len(word) > max_chars:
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


def build_commit_lines(commits: list[dict], max_chars: int = 8) -> list[str]:
    """Turn recent commit messages into short monitor lines (max 6)."""
    lines: list[str] = []
    for commit in commits[:3]:
        msg = str(commit.get("message", "")).strip()
        if not msg:
            continue
        msg = msg.replace("(", " ").replace(")", " ")
        wrapped = _wrap_text(msg, max_chars, 2)
        if wrapped:
            lines.extend(wrapped)
            lines.append("-")
        if len(lines) >= 6:
            break
    if not lines:
        lines = ["FEAT PLAY", "FIX BUG", "COMMIT OK", "-", "PIXEL ROOM", "-"]
    if len(lines) < 5:
        filler = ["-", "PIXEL ROOM", "-", "RAIN MODE", "-"]
        i = 0
        while len(lines) < 5:
            lines.append(filler[i % len(filler)])
            i += 1
    return [ln[:max_chars] for ln in lines[:6]]


def _inpaint_cream_z(img: Image.Image) -> None:
    px = img.load()
    box = (360, 540, 465, 650)
    mask = set()
    for y in range(box[1], box[3]):
        for x in range(box[0], box[2]):
            r, g, b = px[x, y]
            if r > 190 and g > 165 and b > 125 and r > b + 15:
                mask.add((x, y))
    remaining = set(mask)
    while remaining:
        wave: dict[tuple[int, int], tuple[int, int, int]] = {}
        for x, y in list(remaining):
            cols = []
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if box[0] <= nx < box[2] and box[1] <= ny < box[3]:
                    if (nx, ny) not in remaining and (nx, ny) not in wave:
                        cols.append(px[nx, ny])
            if cols:
                wave[(x, y)] = tuple(
                    int(round(sum(c[i] for c in cols) / len(cols))) for i in range(3)
                )
        if not wave:
            break
        for (x, y), col in wave.items():
            px[x, y] = col
            remaining.discard((x, y))


def prepare_base(base: Image.Image) -> Image.Image:
    """Remove static baked Z letters and old mug steam so they can animate."""
    img = base.copy()
    _inpaint_cream_z(img)
    # erase old steam pixels above the mug with wall-like noise
    palette = [WALL] * 80 + [(66, 51, 88)] * 10 + [(68, 50, 86)] * 10
    px = img.load()
    for y in range(390, 435):
        for x in range(1137, 1173):
            h = (x * 73856093 ^ y * 19349663) & 0xFFFFFFFF
            px[x, y] = palette[h % len(palette)]
    return img


def detect_bulbs(base: Image.Image) -> list[tuple[int, int]]:
    px = base.load()
    pts = set()
    for y in range(0, 150):
        for x in range(600, base.width):
            r, g, b = px[x, y]
            if r > 220 and g > 160 and b < 180 and r > b + 40:
                pts.add((x, y))
    centers = []
    while pts:
        p = pts.pop()
        stack = [p]
        sx = sy = 0
        n = 0
        while stack:
            x, y = stack.pop()
            sx += x
            sy += y
            n += 1
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    np = (x + dx, y + dy)
                    if np in pts:
                        pts.remove(np)
                        stack.append(np)
        if n >= 40:
            centers.append((sx // n, sy // n))
    centers.sort()
    return centers


def _draw_rain(img: Image.Image, frame: int, frames: int) -> None:
    d = ImageDraw.Draw(img)
    # safe glass rectangles: left pane and right pane of the window
    panes = [(188, 126, 338, 448), (372, 134, 526, 443)]
    for pane_idx, (x0, y0, x1, y1) in enumerate(panes):
        rw, rh = x1 - x0, y1 - y0
        cyc = rh + 28
        for i in range(20):
            base_x = x0 + 6 + ((i * 37 + 11 + pane_idx * 13) % (rw - 14))
            base_y = (i * 29 + pane_idx * 17) % cyc
            y_start = y0 - 14 + ((base_y + frame * cyc / frames) % cyc)
            length = 16 + (i * 7) % 16
            col = BRIGHT_RAIN if i % 3 == 0 else LIGHT_RAIN
            for k in range(0, length, 4):
                xx = int(base_x - k * 0.35)
                yy = int(y_start + k)
                if y0 <= yy and yy + 3 < y1 and x0 <= xx <= x1 - 3:
                    d.rectangle([xx, yy, xx + 2, yy + 3], fill=col)


def _draw_monitor(img: Image.Image, lines: list[str], frame: int, frames: int) -> None:
    sx0, sy0, sx1, sy1 = SCREEN_BOX
    sw, sh = sx1 - sx0, sy1 - sy0
    screen = Image.new("RGB", (sw, sh), SCREEN_BG)
    draw = ImageDraw.Draw(screen)
    line_h = 17
    total = len(lines) * line_h
    offset = int(frame * total / frames) % total
    for i in range(len(lines) + 5):
        y = 4 + i * line_h - offset
        if -14 < y < sh:
            draw_text(draw, 7, y, lines[i % len(lines)], SCREEN_TEXT, 2)
    # small blinking cursor in the corner
    if (frame // 2) % 2 == 0:
        draw.rectangle([sw - 12, sh - 10, sw - 8, sh - 4], fill=SCREEN_TEXT)
    img.paste(screen, (sx0, sy0))


def _draw_steam(img: Image.Image, frame: int, frames: int) -> None:
    d = ImageDraw.Draw(img)
    for k in range(3):
        t = ((frame / frames) + k / 3.0) % 1.0
        x = 1152 + k * 5 + int(round(4 * math.sin(2 * math.pi * (t + k * 0.2))))
        y = 430 - int(t * 40) + (k % 2) * 2
        if y < 391:
            continue
        col = STEAM_COLS[(k + frame // 4) % len(STEAM_COLS)]
        d.rectangle([x, y, x + 2, y + 2], fill=col)
        if t < 0.65:
            d.point((x + 3, y + 1), fill=STEAM_COLS[0])


def _draw_bulbs(img: Image.Image, bulbs: list[tuple[int, int]], frame: int) -> None:
    px = img.load()
    w, h = img.size
    for i, (cx, cy) in enumerate(bulbs):
        phase = (i + frame // 2) % 4
        if phase >= 2:
            continue
        r_in = 9 if phase == 0 else 7
        r_out = 15 if phase == 0 else 11
        warm = (242, 166, 90)
        mix = 0.30 if phase == 0 else 0.18
        for y in range(max(0, cy - r_out), min(h, cy + r_out + 1)):
            for x in range(max(0, cx - r_out), min(w, cx + r_out + 1)):
                dx, dy = x - cx, y - cy
                dist = dx * dx + dy * dy
                if r_in * r_in <= dist <= r_out * r_out and (x + y + frame) % 2 == 0:
                    r, g, b = px[x, y]
                    px[x, y] = (
                        int(round(r + (warm[0] - r) * mix)),
                        int(round(g + (warm[1] - g) * mix)),
                        int(round(b + (warm[2] - b) * mix)),
                    )


def _draw_zs(img: Image.Image, frame: int, frames: int) -> None:
    d = ImageDraw.Draw(img)
    for k in range(3):
        t = ((frame / frames) + k / 3.0) % 1.0
        if t > 0.88:
            continue
        x = 356 + int(t * 76) + k * 2
        y = 632 - int(t * 78)
        scale = 3 if t < 0.33 else 2
        draw_text(d, x, y, "Z", CREAM, scale)


def render_animated_frame(
    base: Image.Image,
    lines: list[str],
    frame: int,
    frames: int = FRAME_COUNT,
    bulbs: list[tuple[int, int]] | None = None,
) -> Image.Image:
    frames = max(1, int(frames))
    frame = int(frame) % frames
    img = base.copy()
    if bulbs is None:
        bulbs = detect_bulbs(base)
    _draw_rain(img, frame, frames)
    _draw_monitor(img, lines, frame, frames)
    _draw_steam(img, frame, frames)
    _draw_bulbs(img, bulbs, frame)
    _draw_zs(img, frame, frames)
    return img


def build_gif(
    base_path: str | Path,
    out_path: str | Path,
    lines: list[str],
    frames: int = FRAME_COUNT,
    scale: int = 1,
    duration: int = FRAME_MS,
) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames = max(1, int(frames))
    base = prepare_base(Image.open(base_path).convert("RGB"))
    bulbs = detect_bulbs(base)
    rgb_frames = [render_animated_frame(base, lines, i, frames, bulbs=bulbs) for i in range(frames)]
    palette = base.quantize(colors=256, dither=Image.Dither.NONE)
    rendered = []
    for f in rgb_frames:
        q = f.quantize(palette=palette, dither=Image.Dither.NONE)
        if scale != 1:
            q = q.resize((base.width * scale, base.height * scale), Image.Resampling.NEAREST)
        rendered.append(q)
    rendered[0].save(
        out,
        save_all=True,
        append_images=rendered[1:],
        duration=duration,
        loop=0,
        disposal=1,
        optimize=True,
    )
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Animate the pixel room image into a GIF")
    parser.add_argument("--base", default="room.png")
    parser.add_argument("--out", default="room/room.gif")
    parser.add_argument("--user", default="hereticloner")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--frames", type=int, default=FRAME_COUNT)
    parser.add_argument("--scale", type=int, default=1)
    args = parser.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN") or None
    commits = list(SAMPLE_COMMITS)
    if not args.mock:
        try:
            data = fetch_github_data(args.user, token=token)
            if data.get("commits"):
                commits = data["commits"]
        except DataError as exc:
            print(f"warning: using sample commits ({exc})", file=sys.stderr)
    lines = build_commit_lines(commits, max_chars=8)
    try:
        out = build_gif(args.base, args.out, lines, frames=args.frames, scale=args.scale)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {out} ({Path(out).stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
