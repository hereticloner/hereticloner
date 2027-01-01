"""Map live Ankara weather to one of the generated pixel-room scenes."""
from __future__ import annotations

SCENE_KEYS = ("sunny", "partly", "overcast", "rain", "snow", "night")

WEATHER_SCENES = {
    "clear": "sunny",
    "partly": "partly",
    "cloudy": "overcast",
    "fog": "overcast",
    "drizzle": "rain",
    "rain": "rain",
    "storm": "rain",
    "snow": "snow",
}

SCENE_LABELS = {
    "sunny": "SUNNY",
    "partly": "PARTLY",
    "overcast": "CLOUDY",
    "rain": "RAIN",
    "snow": "SNOW",
    "night": "NIGHT",
}


def scene_for_weather(weather: dict) -> str:
    """Pick a scene from an Open-Meteo style weather dict.

    Clear and partly cloudy nights share the starry night scene; rain and snow
    keep their own scene at night so precipitation is still visible.
    """
    category = str(weather.get("category") or "clear")
    is_day = bool(weather.get("is_day", True))
    if not is_day and category in ("clear", "partly"):
        return "night"
    return WEATHER_SCENES.get(category, "partly")


def normalize_scene(key: str) -> str:
    """Accept a known scene key or a weather category; raise ValueError otherwise."""
    raw = str(key or "").strip().lower()
    if raw in SCENE_KEYS:
        return raw
    if raw in WEATHER_SCENES:
        return WEATHER_SCENES[raw]
    raise ValueError(f"unknown scene: {key!r}")
