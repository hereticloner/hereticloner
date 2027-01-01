from pathlib import Path

from PIL import Image

from scripts.animate import (
    build_commit_lines,
    build_gif,
    prepare_base,
    render_animated_frame,
)

BASE = Path(__file__).resolve().parent.parent / "room.png"


def _cream_count(im: Image.Image) -> int:
    px = im.load()
    n = 0
    for y in range(545, 645):
        for x in range(364, 462):
            r, g, b = px[x, y]
            if r > 190 and g > 165 and b > 125 and r > b + 15:
                n += 1
    return n


def test_build_commit_lines():
    lines = build_commit_lines(
        [
            {"message": "feat(play): a visible play button on every song row"},
            {"message": "fix weather fallback for Ankara"},
        ],
        max_chars=8,
    )
    assert 1 <= len(lines) <= 12
    assert all(0 < len(line) <= 8 for line in lines)
    joined = "".join(lines)
    assert "FEAT" in joined or "PLAY" in joined
    fallback = build_commit_lines([])
    assert len(fallback) >= 5 and all(len(line) <= 8 for line in fallback)


def test_prepare_base_removes_static_zs_and_steam():
    base = Image.open(BASE).convert("RGB")
    cleaned = prepare_base(base)
    assert cleaned.size == base.size
    assert _cream_count(cleaned) < _cream_count(base)
    assert _cream_count(cleaned) < 20


def test_render_frame_changes_and_builds_gif(tmp_path):
    base = prepare_base(Image.open(BASE).convert("RGB"))
    f0 = render_animated_frame(base, ["FEAT PLAY", "FIX BUG"], 0, frames=4)
    f1 = render_animated_frame(base, ["FEAT PLAY", "FIX BUG"], 1, frames=4)
    assert f0.size == base.size
    assert f0.tobytes() != f1.tobytes()
    out = build_gif(BASE, tmp_path / "room.gif", ["FEAT PLAY", "FIX BUG"], frames=2)
    assert out.exists()
    with Image.open(out) as im:
        assert im.size == (1280, 800)
        assert im.n_frames == 2
        assert im.info.get("loop") == 0
