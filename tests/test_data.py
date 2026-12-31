from datetime import datetime

import pytest

from scripts.data import (
    DataError,
    fetch_github_data,
    get_weather,
    language_books,
    list_repos,
    recent_commits,
    weather_category,
)


def test_weather_categories():
    assert weather_category(0) == "clear"
    assert weather_category(2) == "partly"
    assert weather_category(3) == "cloudy"
    assert weather_category(45) == "fog"
    assert weather_category(53) == "drizzle"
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
    assert night == {
        "temp_c": 0,
        "category": "clear",
        "is_day": False,
        "phase": "night",
        "sunrise": None,
        "sunset": None,
    }
    day = get_weather(39.93, 32.86, now=datetime(2026, 12, 31, 12, 0))
    assert day["is_day"] is True
    assert day["phase"] == "day"


def test_get_weather_phases(monkeypatch):
    import scripts.data as d

    def fake(url, token=None, timeout=15):
        return {
            "current": {"time": "2026-12-31T08:10", "temperature_2m": -1.2, "weather_code": 71, "is_day": 1},
            "daily": {"sunrise": ["2026-12-31T08:05"], "sunset": ["2026-12-31T17:35"]},
        }

    monkeypatch.setattr(d, "fetch_json", fake)
    dawn = get_weather(39.93, 32.86)
    assert dawn["temp_c"] == -1
    assert dawn["category"] == "snow"
    assert dawn["phase"] == "dawn"
    assert dawn["sunrise"] == "2026-12-31T08:05"

    def dusk_fake(url, token=None, timeout=15):
        r = fake(url, token, timeout)
        r["current"]["time"] = "2026-12-31T17:10"
        return r

    monkeypatch.setattr(d, "fetch_json", dusk_fake)
    dusk = get_weather(39.93, 32.86)
    assert dusk["phase"] == "dusk"


REPOS = [
    {"name": "a", "archived": False, "size": 100},
    {"name": "u", "archived": False, "size": 100},
    {"name": "old", "archived": True, "size": 100},
    {"name": "empty", "archived": False, "size": 0},
    {"name": "fork", "archived": False, "size": 50},
]


def fake_fetch(url, token=None, timeout=15):
    if "/users/u/repos" in url:
        return REPOS
    if "/repos/u/a/languages" in url:
        return {"Python": 1000, "JavaScript": 500}
    if "/repos/u/fork/languages" in url:
        return {"Python": 300, "Rust": 900}
    if "/repos/u/a/commits" in url:
        return [
            {
                "sha": "s1",
                "commit": {"message": "first\nbody", "author": {"date": "2026-12-30T10:00:00Z"}},
            }
        ]
    if "/repos/u/fork/commits" in url:
        return [
            {
                "sha": "s2",
                "commit": {"message": "second", "author": {"date": "2026-12-31T10:00:00Z"}},
            }
        ]
    if "/events/public" in url:
        return [
            {
                "type": "PushEvent",
                "payload": {"commits": [{"sha": "s3", "message": "event commit"}]},
                "created_at": "2026-12-29T10:00:00Z",
            }
        ]
    raise AssertionError(url)


def test_list_repos_filters_and_caps():
    assert [r["name"] for r in list_repos("u", fetch=fake_fetch)] == ["a", "fork"]


def test_commits_and_fallback_dedupe():
    repos = list_repos("u", fetch=fake_fetch)
    commits = recent_commits("u", repos, fetch=fake_fetch)
    assert [c["sha"] for c in commits] == ["s2", "s1", "s3"]
    assert commits[1]["message"] == "first"


def test_language_books_aggregates():
    repos = list_repos("u", fetch=fake_fetch)
    assert language_books("u", repos, fetch=fake_fetch) == ["Python", "Rust", "JavaScript"]
    data = fetch_github_data("u", fetch=fake_fetch)
    assert data["language_bytes"] == {"Python": 1300, "Rust": 900, "JavaScript": 500}


def test_partial_repo_failure_skips_repo():
    def flaky(url, token=None, timeout=15):
        if "/repos/u/fork/commits" in url or "/repos/u/fork/languages" in url:
            raise OSError("boom")
        return fake_fetch(url, token, timeout)

    data = fetch_github_data("u", fetch=flaky)
    assert data["commits"][0]["sha"] == "s1"
    assert "Rust" not in data["languages"]


def test_all_repos_failing_raises():
    def dead(url, token=None, timeout=15):
        if "/users/u/repos" in url:
            return REPOS
        raise OSError("down")

    with pytest.raises(DataError):
        fetch_github_data("u", fetch=dead)
