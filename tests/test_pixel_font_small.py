from PIL import Image, ImageDraw

from scripts.pixel_font_small import draw_small_text, small_text_width


def test_small_font_is_compact_and_draws_pixels():
    assert small_text_width("FEAT PLAY", 2) == len("FEAT PLAY") * 8 - 2
    im = Image.new("RGB", (80, 16), (0, 0, 0))
    d = ImageDraw.Draw(im)
    draw_small_text(d, 2, 2, "FEAT PLAY", (255, 255, 255), 2)
    bbox = im.getbbox()
    assert bbox is not None
    x0, y0, x1, y1 = bbox
    assert 2 <= x0 < x1 <= 2 + small_text_width("FEAT PLAY", 2)
    assert 2 <= y0 < y1 <= 2 + 10
    # much smaller than the old 5x7 font at 2x (14 px tall)
    assert y1 - y0 <= 10
