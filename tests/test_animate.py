from pathlib import Path

from PIL import Image

from scripts.animate import (
    build_commit_lines,
    build_gif,
    load_manifest,
    render_animated_frame,
    _draw_screens,
)
from scripts.scenes import SCENE_KEYS

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "scenes.json"


def test_build_commit_lines():
    lines = build_commit_lines(
        [
            {"message": "feat(play): a visible play button on every song row"},
            {"message": "fix weather fallback for Ankara"},
        ],
        max_chars=9,
    )
    assert 1 <= len(lines) <= 9
    assert all(0 < len(line) <= 9 for line in lines)
    joined = "".join(lines)
    assert "FEAT" in joined or "PLAY" in joined
    fallback = build_commit_lines([], max_chars=9)
    assert len(fallback) >= 5 and all(len(line) <= 9 for line in fallback)


def test_manifest_has_all_scenes_and_images():
    manifest = load_manifest(MANIFEST)
    assert manifest["size"] == [1280, 800]
    for key in SCENE_KEYS:
        scene = manifest["scenes"][key]
        image_path = ROOT / scene["image"]
        assert image_path.exists(), image_path
        with Image.open(image_path) as im:
            assert im.size == (1280, 800)
        assert len(scene["window_panes"]) >= 1
        assert [s["kind"] for s in scene["screens"]] == ["commits", "status"]
        for rect in scene["window_panes"] + [s["rect"] for s in scene["screens"]]:
            x0, y0, x1, y1 = rect
            assert 0 <= x0 < x1 <= 1280
            assert 0 <= y0 < y1 <= 800


def test_render_animated_frame_changes_for_every_scene():
    manifest = load_manifest(MANIFEST)
    base = Image.new("RGB", (1280, 800), (34, 38, 48))
    for key in SCENE_KEYS:
        scene = manifest["scenes"][key]
        f0 = render_animated_frame(base, scene, ["FEAT PLAY", "FIX BUG"], 0, frames=4, fx_key=key)
        f1 = render_animated_frame(base, scene, ["FEAT PLAY", "FIX BUG"], 1, frames=4, fx_key=key)
        assert f0.size == base.size
        assert f0.tobytes() != f1.tobytes(), key


def test_screens_stay_inside_their_rects():
    manifest = load_manifest(MANIFEST)
    base = Image.new("RGB", (1280, 800), (255, 255, 255))
    scene = manifest["scenes"]["rain"]
    _draw_screens(base, scene, ["FEAT PLAY", "FIX BUG", "COMMIT OK", "-"], 3, 8)
    px = base.load()
    changed = [
        (x, y)
        for y in range(800)
        for x in range(1280)
        if px[x, y] != (255, 255, 255)
    ]
    assert changed
    allowed = []
    for screen in scene["screens"]:
        x0, y0, x1, y1 = screen["rect"]
        allowed.append((x0, y0, x1, y1))
    for x, y in changed:
        assert any(x0 <= x < x1 and y0 <= y < y1 for x0, y0, x1, y1 in allowed), (x, y)


def test_build_gif(tmp_path):
    manifest = load_manifest(MANIFEST)
    out = build_gif(manifest, "sunny", tmp_path / "room.gif", ["FEAT PLAY", "FIX BUG", "COMMIT OK"], frames=2)
    assert out.exists() and out.stat().st_size < 3_000_000
    with Image.open(out) as im:
        assert im.size == (1280, 800)
        assert im.n_frames == 2
        assert im.info.get("loop") == 0
