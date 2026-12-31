from datetime import datetime
from scripts.data import weather_category, get_weather


def test_weather_categories():
    assert weather_category(0) == "clear"
    assert weather_category(2) == "partly"
    assert weather_category(3) == "cloudy"
    assert weather_category(45) == "fog"
    assert weather_category(61) == "rain"
    assert weather_category(81) == "rain"
    assert weather_category(73) == "snow"
    assert weather_category(86) == "snow"
    assert weather_category(95) == "storm"
    assert weather_category(999) == "clear"


def test_get_weather_fallback_on_error(monkeypatch):
    import scripts.data as d

    def boom(*a, **k):
        raise OSError("offline")

    monkeypatch.setattr(d, "fetch_json", boom)
    night = get_weather(39.93, 32.86, now=datetime(2026, 12, 31, 23, 0))
    assert night == {"temp_c": 0, "category": "clear", "is_day": False}
    day = get_weather(39.93, 32.86, now=datetime(2026, 12, 31, 12, 0))
    assert day["is_day"] is True
