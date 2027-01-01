import pytest

from scripts.scenes import normalize_scene, scene_for_weather


@pytest.mark.parametrize(
    ("category", "is_day", "expected"),
    [
        ("clear", True, "sunny"),
        ("partly", True, "partly"),
        ("cloudy", True, "overcast"),
        ("fog", True, "overcast"),
        ("drizzle", True, "rain"),
        ("rain", True, "rain"),
        ("storm", True, "rain"),
        ("snow", True, "snow"),
        ("clear", False, "night"),
        ("partly", False, "night"),
        ("rain", False, "rain"),
        ("snow", False, "snow"),
        ("unknown", True, "partly"),
    ],
)
def test_scene_for_weather(category, is_day, expected):
    assert scene_for_weather({"category": category, "is_day": is_day}) == expected


def test_normalize_scene_accepts_keys_and_categories():
    assert normalize_scene("rain") == "rain"
    assert normalize_scene("storm") == "rain"
    assert normalize_scene("clear") == "sunny"
    with pytest.raises(ValueError):
        normalize_scene("volcano")
