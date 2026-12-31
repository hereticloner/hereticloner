from PIL import Image

from scripts.scene import language_color, render_frame, render_gif, sample_state, truncate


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
