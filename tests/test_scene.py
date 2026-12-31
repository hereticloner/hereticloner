from PIL import Image

from scripts.scene import (
    FRAME_COUNT,
    FRAME_MS,
    language_color,
    render_frame,
    render_gif,
    sample_state,
    truncate,
    wrap_text,
)


def test_claude_animation_constants_and_wrap():
    assert FRAME_COUNT == 16
    assert FRAME_MS == 150
    lines = wrap_text("feat(play): a visible play button on every song row", 13, 3)
    assert 1 <= len(lines) <= 3
    assert all(len(line) <= 13 for line in lines)


def test_truncate_and_colors():
    assert truncate("hello\nworld", 20) == "HELLO"
    assert truncate("abcdefghij", 6) == "ABC..."
    assert language_color("Python") != language_color("Rust")
    assert language_color("UnknownLang") == language_color("UnknownLang")


def test_render_frame_size_and_empty_state():
    img = render_frame(
        {
            "city": "Ankara",
            "weather": {"temp_c": -1, "category": "snow", "is_day": False},
            "commits": [],
            "languages": [],
        },
        3,
    )
    assert img.size == (240, 150)
    assert img.mode == "RGB"


def test_render_gif(tmp_path):
    out = render_gif(sample_state, tmp_path / "room.gif", frames=4, scale=2)
    assert out.exists() and out.stat().st_size < 3_000_000
    with Image.open(out) as im:
        assert im.size == (480, 300)
        assert im.n_frames == 4
        assert im.info.get("loop") == 0


def test_monitor_text_stays_inside_screen():
    text_col = (143, 240, 164)
    states = [
        {
            "city": "Ankara",
            "weather": {"temp_c": -1, "category": "clear", "is_day": False},
            "commits": [{"message": "X" * 120 + " 🚀 emoji commit"}],
            "languages": [],
        },
        {
            "city": "Ankara",
            "weather": {"temp_c": -1, "category": "clear", "is_day": False},
            "commits": [],
            "languages": [],
        },
    ]
    for state in states:
        for frame in range(12):
            img = render_frame(state, frame)
            px = img.load()
            outside = [
                (x, y)
                for y in range(150)
                for x in range(240)
                if px[x, y] == text_col and not (140 <= x <= 222 and 61 <= y <= 87)
            ]
            assert outside == []
