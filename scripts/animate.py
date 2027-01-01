"""Animate the generated pixel-room scenes into a looping GIF.

Each scene in ``scenes.json`` keeps the room artwork and points at the window
panes, monitor rectangles and ambient light positions that can move. A live
Ankara weather lookup picks the scene before the GIF is rendered.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.data import DataError, fetch_github_data, get_weather
    from scripts.pixel_font import draw_text, text_width
    from scripts.scenes import SCENE_KEYS, SCENE_LABELS, normalize_scene, scene_for_weather
else:
    from .data import DataError, fetch_github_data, get_weather
    from .pixel_font import draw_text, text_width
    from .scenes import SCENE_KEYS, SCENE_LABELS, normalize_scene, scene_for_weather

FRAME_COUNT = 16
FRAME_MS = 150
DEFAULT_SIZE = (1280, 800)
ANKARA = (39.9334, 32.8597)

SAMPLE_COMMITS = [
    {"message": "feat(play): a visible play button on every song row"},
    {"message": "fix weather fallback for Ankara"},
    {"message": "improve language bookshelf layout"},
]

DEFAULT_FG = (142, 214, 152)
DEFAULT_BG = (19, 27, 30)
DEFAULT_ACCENT = (255, 196, 104)
RAIN_COLORS = ((150, 190, 226), (190, 222, 246))
SNOW_COLORS = ((244, 248, 255), (210, 226, 246))
STAR_COLORS = ((255, 250, 220), (190, 214, 255), (255, 226, 164))
CLOUD_DAY = (250, 252, 255, 46)
CLOUD_GREY = (120, 128, 150, 40)
SUN_MOTE = (255, 236, 160, 170)


# ---------------------------------------------------------------------------
# Commit text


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


def build_commit_lines(commits: list[dict], max_chars: int = 11) -> list[str]:
    """Turn recent commit messages into short monitor lines."""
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
        lines = [ln[:max_chars] for ln in ["FEAT PLAY", "FIX BUG", "COMMIT OK", "-", "PIXEL ROOM", "-"]]
    if len(lines) < 5:
        filler = ["-", "PIXEL ROOM", "-", "ANKARA", "-"]
        i = 0
        while len(lines) < 5:
            lines.append(filler[i % len(filler)][:max_chars])
            i += 1
    return [ln[:max_chars] for ln in lines[:6]]


# ---------------------------------------------------------------------------
# Manifest


def load_manifest(path: str | Path) -> dict:
    """Load and lightly validate scenes.json."""
    manifest_path = Path(path)
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    size = tuple(data.get("size") or DEFAULT_SIZE)
    if len(size) != 2 or min(size) < 100:
        raise ValueError(f"invalid manifest size: {size}")
    scenes = data.get("scenes") or {}
    missing = [key for key in SCENE_KEYS if key not in scenes]
    if missing:
        raise ValueError(f"manifest missing scenes: {', '.join(missing)}")
    data["size"] = list(size)
    data["_dir"] = str(manifest_path.parent)
    return data


def scene_image_path(manifest: dict, scene: dict) -> Path:
    return Path(manifest.get("_dir", ".")) / scene["image"]


# ---------------------------------------------------------------------------
# Window weather effects


def _draw_rain(pane: Image.Image, frame: int, frames: int, colors: tuple) -> None:
    w, h = pane.size
    d = ImageDraw.Draw(pane, "RGBA")
    count = max(10, int(w * h / 1600))
    for i in range(count):
        prog = ((i * 0.618 + frame / frames) % 1.0)
        x = (i * 53 + 17) % (w + 30) - 12 - prog * 16
        y = -18 + prog * (h + 36)
        length = 9 + (i * 7) % 9
        col = colors[1] if i % 3 == 0 else colors[0]
        for k in range(0, length, 3):
            xx = int(round(x - k * 0.28))
            yy = int(round(y + k))
            d.rectangle([xx, yy, xx + 1, yy + 3], fill=(*col, 205))


def _draw_snow(pane: Image.Image, frame: int, frames: int, colors: tuple) -> None:
    w, h = pane.size
    d = ImageDraw.Draw(pane, "RGBA")
    count = max(12, int(w * h / 1300))
    for i in range(count):
        prog = ((i * 0.37 + frame / frames) % 1.0)
        y = -4 + prog * (h + 8)
        x = ((i * 47 + 11) % max(1, w)) + math.sin((prog * 1.6 + i * 0.13) * math.tau) * 6
        size = 3 if i % 5 == 0 else 2
        col = colors[0] if i % 3 else colors[1]
        xi = int(round(x))
        yi = int(round(y))
        d.rectangle([xi, yi, xi + size - 1, yi + size - 1], fill=(*col, 225))


def _draw_clouds(pane: Image.Image, frame: int, frames: int, color: tuple) -> None:
    w, h = pane.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    for i in range(2):
        blob_w = max(18, int(w * (0.24 if i == 0 else 0.17)))
        blob_h = max(5, int(h * (0.055 if i == 0 else 0.04)))
        travel = w + blob_w * 2
        x = -blob_w + ((frame / frames + i * 0.43) % 1.0) * travel
        y = h * (0.12 + i * 0.11)
        xi, yi = int(round(x)), int(round(y))
        for row in range(blob_h):
            inset = abs(row - blob_h // 2) * 2
            d.rectangle(
                [xi + inset, yi + row, xi + blob_w - inset, yi + row],
                fill=color,
            )
    pane.alpha_composite(layer)


def _draw_sunny(pane: Image.Image, frame: int, frames: int) -> None:
    w, h = pane.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    # warm motes drifting slowly upward in the open sky
    for i in range(9):
        t = (frame / frames + i * 0.17) % 1.0
        x = (i * 41 + 7) % max(1, w) + math.sin((t + i * 0.2) * math.tau) * 5
        y = h * (0.16 + ((i * 0.13) % 0.48)) - t * 12
        d.rectangle([int(round(x)), int(round(y)), int(round(x)) + 1, int(round(y)) + 1], fill=SUN_MOTE)
    # two tiny birds crossing the upper glass once per loop
    for i in range(2):
        p = (frame / frames + i * 0.5) % 1.0
        bx = int(-10 + p * (w + 20))
        by = int(h * (0.17 + i * 0.09) + math.sin(p * math.tau * 3) * 2)
        flap = 1 if (frame + i) % 3 else 0
        for dx in (-3, 3):
            d.point((bx + dx, by), fill=(54, 66, 82, 190))
        d.point((bx, by + flap), fill=(54, 66, 82, 170))
    pane.alpha_composite(layer)


def _draw_night(pane: Image.Image, frame: int, frames: int, index: int) -> None:
    w, h = pane.size
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer, "RGBA")
    for i in range(22):
        x = (i * 67 + 13) % max(1, w - 4)
        y = (i * 29 + 7) % max(1, int(h * 0.62))
        phase = (i + frame // 2) % 4
        if phase >= 3:
            continue
        size = 2 if phase == 0 and i % 4 == 0 else 1
        col = STAR_COLORS[i % len(STAR_COLORS)]
        d.rectangle([x, y, x + size, y + size], fill=(*col, 230 if phase == 0 else 140))
    # one short shooting star crosses the largest pane at the end of the loop
    if index == 0 and 5 <= frame <= 9:
        p = (frame - 5) / 4.0
        sx = int(w * 0.12 + p * w * 0.3)
        sy = int(h * 0.1 + p * h * 0.08)
        for k in range(4):
            d.point((sx - k * 2, sy - k), fill=(255, 250, 220, 230 - k * 45))
    pane.alpha_composite(layer)


def _draw_weather(img: Image.Image, scene: dict, fx_key: str, frame: int, frames: int) -> None:
    panes = scene.get("window_panes") or []
    if not panes:
        return
    colors = scene.get("weather_colors") or {}
    for idx, rect in enumerate(panes):
        x0, y0, x1, y1 = (int(v) for v in rect)
        if x1 - x0 < 6 or y1 - y0 < 6:
            continue
        pane = Image.new("RGBA", (x1 - x0, y1 - y0), (0, 0, 0, 0))
        if fx_key == "rain":
            palette = colors.get("rain") or RAIN_COLORS
            _draw_rain(pane, frame, frames, tuple(tuple(c) for c in palette))
        elif fx_key == "snow":
            palette = colors.get("snow") or SNOW_COLORS
            _draw_snow(pane, frame, frames, tuple(tuple(c) for c in palette))
        elif fx_key == "partly":
            _draw_clouds(pane, frame, frames, CLOUD_DAY)
            _draw_sunny(pane, frame, frames)
        elif fx_key == "overcast":
            _draw_clouds(pane, frame, frames, CLOUD_GREY)
        elif fx_key == "sunny":
            _draw_sunny(pane, frame, frames)
        elif fx_key == "night":
            _draw_night(pane, frame, frames, idx)
        img.paste(pane, (x0, y0), pane)


# ---------------------------------------------------------------------------
# Monitors


def _fit_scale(width: int, height: int, longest: int, lines: int = 2) -> int:
    for scale in (3, 2, 1):
        if (
            text_width("X" * longest, scale) <= width - 10
            and 7 * scale + (lines - 1) * (9 * scale) <= height - 8
        ):
            return scale
    return 1


def _draw_commits(panel: Image.Image, lines: list[str], frame: int, frames: int, fg: tuple) -> None:
    w, h = panel.size
    d = ImageDraw.Draw(panel)
    longest = max(len(line) for line in lines) if lines else 1
    scale = _fit_scale(w, h, longest)
    line_h = 9 * scale
    total = max(1, len(lines) * line_h)
    offset = int(round(frame * total / frames)) % total
    visible = h // line_h + 2
    for i in range(visible + 1):
        y = 4 + i * line_h - offset
        if -line_h < y < h:
            draw_text(d, 5, y, lines[i % len(lines)], fg, scale)
    if (frame // 2) % 2 == 0:
        cw = max(2, 2 * scale)
        d.rectangle([w - cw - 4, h - cw - 4, w - 5, h - 5], fill=fg)


def _draw_status(
    panel: Image.Image,
    label: str,
    frame: int,
    frames: int,
    fg: tuple,
    accent: tuple,
) -> None:
    w, h = panel.size
    d = ImageDraw.Draw(panel)
    top = "ANKARA"
    top_scale = 2 if w >= 100 and h >= 70 else 1
    if text_width(top, top_scale) > w - 10:
        top_scale = 1
    draw_text(d, 5, 5, top, accent, top_scale)
    # thin divider
    d.line([(5, 7 + 7 * top_scale + 2), (w - 6, 7 + 7 * top_scale + 2)], fill=fg)

    cond = (label or "").strip().upper()
    cond_scale = _fit_scale(w, max(24, h // 2), len(cond) or 1, lines=1)
    cond_y = 11 + 7 * top_scale + 2
    draw_text(d, 5, cond_y, cond, fg, cond_scale)

    # tiny animated level meter under the weather name
    bars = 6
    base_y = h - 5
    max_bar = max(6, h - cond_y - 7 * cond_scale - 14)
    bar_w = max(2, min(4, (w - 10) // (bars * 2)))
    gap = bar_w
    for i in range(bars):
        phase = (frame + i * 3) % frames
        height = 3 + int(round((0.5 + 0.5 * math.sin(phase / frames * math.tau + i * 0.9)) * (max_bar - 3)))
        x = 5 + i * (bar_w + gap)
        d.rectangle([x, base_y - height, x + bar_w - 1, base_y], fill=fg)
    if (frame // 2) % 2 == 0:
        d.rectangle([w - 8, 5, w - 5, 8], fill=fg)


def _draw_screens(img: Image.Image, scene: dict, lines: list[str], frame: int, frames: int) -> None:
    for screen in scene.get("screens") or []:
        x0, y0, x1, y1 = (int(v) for v in screen["rect"])
        if x1 - x0 < 8 or y1 - y0 < 8:
            continue
        bg = tuple(screen.get("bg") or DEFAULT_BG)
        fg = tuple(screen.get("fg") or DEFAULT_FG)
        accent = tuple(screen.get("accent") or DEFAULT_ACCENT)
        panel = Image.new("RGB", (x1 - x0, y1 - y0), bg)
        kind = screen.get("kind", "commits")
        if kind == "status":
            _draw_status(panel, screen.get("label") or scene.get("label", ""), frame, frames, fg, accent)
        else:
            _draw_commits(panel, lines, frame, frames, fg)
        img.paste(panel, (x0, y0))


# ---------------------------------------------------------------------------
# Ambient lights


def _blend_pixel(px, x: int, y: int, color: tuple, amount: float) -> None:
    r, g, b = px[x, y]
    px[x, y] = (
        int(round(r + (color[0] - r) * amount)),
        int(round(g + (color[1] - g) * amount)),
        int(round(b + (color[2] - b) * amount)),
    )


def _draw_twinkles(img: Image.Image, scene: dict, frame: int, frames: int) -> None:
    lights = scene.get("fairy") or []
    if not lights:
        return
    px = img.load()
    w, h = img.size
    radius = int(scene.get("fairy_radius", 9))
    color = tuple(scene.get("fairy_color") or (255, 190, 96))
    for i, point in enumerate(lights):
        cx, cy = int(point[0]), int(point[1])
        phase = (i * 3 + frame // 2) % 4
        if phase >= 2:
            continue
        amount = 0.34 if phase == 0 else 0.20
        r_out = radius if phase == 0 else max(4, radius - 3)
        for y in range(max(0, cy - r_out), min(h, cy + r_out + 1)):
            for x in range(max(0, cx - r_out), min(w, cx + r_out + 1)):
                dx, dy = x - cx, y - cy
                dist = dx * dx + dy * dy
                if r_out * r_out * 0.45 <= dist <= r_out * r_out and (x + y + frame) % 2 == 0:
                    _blend_pixel(px, x, y, color, amount * (1.0 - dist / (r_out * r_out + 1)) + 0.06)


def _draw_leds(img: Image.Image, scene: dict, frame: int, frames: int) -> None:
    leds = scene.get("leds") or []
    if not leds:
        return
    px = img.load()
    w, h = img.size
    for i, led in enumerate(leds):
        cx, cy = int(led[0]), int(led[1])
        color = tuple(led[2:5]) if len(led) >= 5 else (120, 220, 255)
        pulse = 0.5 + 0.5 * math.sin((frame / frames + i * 0.3) * math.tau)
        amount = 0.15 + 0.5 * pulse
        for y in range(max(0, cy - 3), min(h, cy + 4)):
            for x in range(max(0, cx - 3), min(w, cx + 4)):
                if (x - cx) ** 2 + (y - cy) ** 2 <= 9:
                    _blend_pixel(px, x, y, color, amount if (x - cx) ** 2 + (y - cy) ** 2 <= 5 else amount * 0.45)


def render_animated_frame(
    base: Image.Image,
    scene: dict,
    lines: list[str],
    frame: int,
    frames: int = FRAME_COUNT,
    fx_key: str | None = None,
) -> Image.Image:
    frames = max(1, int(frames))
    frame = int(frame) % frames
    img = base.convert("RGB").copy()
    if fx_key is None:
        fx_key = str(scene.get("fx") or "partly")
    _draw_weather(img, scene, fx_key, frame, frames)
    _draw_screens(img, scene, lines, frame, frames)
    _draw_twinkles(img, scene, frame, frames)
    _draw_leds(img, scene, frame, frames)
    return img


def build_gif(
    manifest: dict,
    scene_key: str,
    out_path: str | Path,
    lines: list[str],
    frames: int = FRAME_COUNT,
    duration: int = FRAME_MS,
) -> Path:
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    frames = max(1, int(frames))
    scene = manifest["scenes"][scene_key]
    base = Image.open(scene_image_path(manifest, scene)).convert("RGB")
    expected = tuple(manifest.get("size") or DEFAULT_SIZE)
    if base.size != expected:
        base = base.resize(expected, Image.Resampling.NEAREST)
    fx_key = str(scene.get("fx") or scene_key)
    rgb_frames = [
        render_animated_frame(base, scene, lines, i, frames, fx_key=fx_key)
        for i in range(frames)
    ]
    # Build one shared palette from the base plus a representative frame so
    # animated text and weather colours survive quantisation.
    sheet = Image.new("RGB", (base.width, base.height * 2))
    sheet.paste(base, (0, 0))
    sheet.paste(rgb_frames[0], (0, base.height))
    palette = sheet.quantize(colors=256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    rendered = [
        f.quantize(palette=palette, dither=Image.Dither.NONE)
        for f in rgb_frames
    ]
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


def resolve_scene_key(manifest: dict, requested: str | None, mock: bool) -> tuple[str, dict | None]:
    """Return the scene key and the weather dict used to choose it."""
    if requested:
        return normalize_scene(requested), None
    if mock:
        return str(manifest.get("fallback") or "partly"), None
    weather = get_weather(*ANKARA)
    # get_weather falls back to an offline stub with no sunrise/sunset.
    if weather.get("sunrise") is None and weather.get("sunset") is None:
        return str(manifest.get("fallback") or "partly"), weather
    return scene_for_weather(weather), weather


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Animate the pixel room scenes into a GIF")
    parser.add_argument("--manifest", default="scenes.json")
    parser.add_argument("--scene", default=None, help="override scene: sunny|partly|overcast|rain|snow|night")
    parser.add_argument("--out", default="room/room.gif")
    parser.add_argument("--user", default="hereticloner")
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--frames", type=int, default=FRAME_COUNT)
    args = parser.parse_args(argv)

    try:
        manifest = load_manifest(args.manifest)
        key, weather = resolve_scene_key(manifest, args.scene, args.mock)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    if weather is not None and args.scene is None:
        print(f"Ankara weather: category={weather.get('category')} is_day={weather.get('is_day')}")
    print(f"scene: {key}")

    token = os.environ.get("GITHUB_TOKEN") or None
    commits = list(SAMPLE_COMMITS)
    if not args.mock:
        try:
            data = fetch_github_data(args.user, token=token)
            if data.get("commits"):
                commits = data["commits"]
        except DataError as exc:
            print(f"warning: using sample commits ({exc})", file=sys.stderr)
    lines = build_commit_lines(commits, max_chars=11)
    try:
        out = build_gif(manifest, key, args.out, lines, frames=args.frames)
    except Exception as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {out} ({Path(out).stat().st_size} bytes, {len(lines)} commit lines)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
