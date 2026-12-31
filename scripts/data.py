"""Data helpers: weather from Open-Meteo and GitHub public profile data."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen


class DataError(Exception):
    """Raised when required source data cannot be fetched."""


def weather_category(code: int) -> str:
    """Map a WMO weather code to one of seven scene categories."""
    if code == 0:
        return "clear"
    if code in (1, 2):
        return "partly"
    if code == 3:
        return "cloudy"
    if code in (45, 48):
        return "fog"
    if code in range(51, 68) or code in range(80, 83):
        return "rain"
    if code in range(71, 78) or code in (85, 86):
        return "snow"
    if 95 <= code <= 99:
        return "storm"
    return "clear"


def fetch_json(url: str, token: str | None = None, timeout: float = 15) -> Any:
    """GET a JSON document with urllib; optional bearer token."""
    headers = {
        "User-Agent": "pixel-room",
        "Accept": "application/vnd.github+json" if "api.github.com" in url else "application/json",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = Request(url, headers=headers)
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_weather(
    lat: float,
    lon: float,
    timeout: float = 15,
    now: datetime | None = None,
) -> dict:
    """Fetch current weather; fall back to a clear sky on any failure."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,weather_code,is_day&timezone=Europe/Istanbul"
    )
    try:
        data = fetch_json(url, timeout=timeout)
        cur = data["current"]
        return {
            "temp_c": int(round(float(cur["temperature_2m"]))),
            "category": weather_category(int(cur["weather_code"])),
            "is_day": bool(cur["is_day"]),
        }
    except Exception:
        now = now or datetime.now()
        return {"temp_c": 0, "category": "clear", "is_day": 6 <= now.hour < 19}
