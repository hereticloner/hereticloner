"""Data helpers: weather from Open-Meteo and GitHub public profile data."""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from urllib.parse import quote
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

ISTANBUL = ZoneInfo("Europe/Istanbul")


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
    if 51 <= code <= 57:
        return "drizzle"
    if 61 <= code <= 67 or 80 <= code <= 82:
        return "rain"
    if 71 <= code <= 77 or code in (85, 86):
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


def _parse_local(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ISTANBUL)
    return dt.astimezone(ISTANBUL)


def _phase(now: datetime, sunrise: datetime | None, sunset: datetime | None, is_day: bool) -> str:
    if not is_day:
        return "night"
    if sunrise is not None and 0 <= (now - sunrise).total_seconds() <= 3600:
        return "dawn"
    if sunset is not None and 0 <= (sunset - now).total_seconds() <= 3600:
        return "dusk"
    return "day"


def _fallback_phase(hour: int) -> str:
    if hour < 6 or hour >= 20:
        return "night"
    if hour < 8:
        return "dawn"
    if hour < 18:
        return "day"
    return "dusk"


def get_weather(
    lat: float,
    lon: float,
    timeout: float = 15,
    now: datetime | None = None,
) -> dict:
    """Fetch current weather and sky phase; fall back to a clear sky on failure."""
    url = (
        "https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        "&current=temperature_2m,weather_code,is_day&daily=sunrise,sunset"
        "&forecast_days=1&timezone=Europe/Istanbul"
    )
    try:
        data = fetch_json(url, timeout=timeout)
        cur = data["current"]
        is_day = bool(cur["is_day"])
        daily = data.get("daily") or {}
        sunrise_s = (daily.get("sunrise") or [None])[0]
        sunset_s = (daily.get("sunset") or [None])[0]
        sunrise = _parse_local(sunrise_s)
        sunset = _parse_local(sunset_s)
        cur_time = _parse_local(cur.get("time"))
        if cur_time is None:
            cur_time = datetime.now(ISTANBUL)
        return {
            "temp_c": int(round(float(cur["temperature_2m"]))),
            "category": weather_category(int(cur["weather_code"])),
            "is_day": is_day,
            "phase": _phase(cur_time, sunrise, sunset, is_day),
            "sunrise": sunrise_s,
            "sunset": sunset_s,
        }
    except Exception:
        now = now or datetime.now(ISTANBUL)
        return {
            "temp_c": 0,
            "category": "clear",
            "is_day": 6 <= now.hour < 19,
            "phase": _fallback_phase(now.hour),
            "sunrise": None,
            "sunset": None,
        }


API = "https://api.github.com"


def list_repos(
    user: str,
    token: str | None = None,
    limit: int = 10,
    fetch=fetch_json,
) -> list[dict]:
    """Return the user's most recently pushed public repos, forks included."""
    url = f"{API}/users/{quote(user)}/repos?sort=pushed&per_page=30&type=owner"
    try:
        raw = fetch(url, token=token)
    except Exception as exc:
        raise DataError(f"could not list repos for {user}: {exc}") from exc
    if not isinstance(raw, list):
        raise DataError(f"unexpected repos response for {user}")
    repos = [
        r
        for r in raw
        if isinstance(r, dict)
        and not r.get("archived")
        and int(r.get("size") or 0) > 0
        and str(r.get("name", "")).lower() != user.lower()
    ]
    return repos[:limit]


def _repo_name(repo: dict) -> str:
    return str(repo["name"])


def recent_commits(
    user: str,
    repos: list[dict],
    token: str | None = None,
    fetch=fetch_json,
    stats: dict | None = None,
) -> list[dict]:
    """Collect recent authored commits; fall back to public push events."""
    commits: list[dict] = []
    seen: set[str] = set()
    ok = 0
    for repo in repos:
        name = _repo_name(repo)
        url = (
            f"{API}/repos/{quote(user)}/{quote(name)}/commits"
            f"?author={quote(user)}&per_page=3"
        )
        try:
            raw = fetch(url, token=token)
        except Exception:
            continue
        ok += 1
        for item in raw if isinstance(raw, list) else []:
            sha = str(item.get("sha", ""))
            if not sha or sha in seen:
                continue
            commit = item.get("commit") or {}
            msg = str(commit.get("message", "")).strip().splitlines()
            date = str((commit.get("author") or {}).get("date", ""))
            seen.add(sha)
            commits.append(
                {"sha": sha, "message": msg[0] if msg else "", "repo": name, "date": date}
            )
    if stats is not None:
        stats["commits_ok"] = stats.get("commits_ok", 0) + ok

    if len(commits) < 3:
        try:
            events = fetch(f"{API}/users/{quote(user)}/events/public?per_page=100", token=token)
        except Exception:
            events = []
        for event in events if isinstance(events, list) else []:
            if event.get("type") != "PushEvent":
                continue
            created = str(event.get("created_at", ""))
            for item in (event.get("payload") or {}).get("commits") or []:
                sha = str(item.get("sha", ""))
                if not sha or sha in seen:
                    continue
                msg = str(item.get("message", "")).strip().splitlines()
                seen.add(sha)
                commits.append(
                    {
                        "sha": sha,
                        "message": msg[0] if msg else "",
                        "repo": "",
                        "date": created,
                    }
                )

    commits.sort(key=lambda c: c.get("date", ""), reverse=True)
    return commits[:12]


def _language_totals(
    user: str,
    repos: list[dict],
    token: str | None = None,
    fetch=fetch_json,
    stats: dict | None = None,
) -> dict[str, int]:
    totals: dict[str, int] = {}
    ok = 0
    for repo in repos:
        name = _repo_name(repo)
        url = f"{API}/repos/{quote(user)}/{quote(name)}/languages"
        try:
            raw = fetch(url, token=token)
        except Exception:
            continue
        if not isinstance(raw, dict):
            continue
        ok += 1
        for lang, size in raw.items():
            totals[str(lang)] = totals.get(str(lang), 0) + int(size or 0)
    if stats is not None:
        stats["langs_ok"] = stats.get("langs_ok", 0) + ok
    return totals


def language_books(
    user: str,
    repos: list[dict],
    token: str | None = None,
    fetch=fetch_json,
    stats: dict | None = None,
) -> list[str]:
    """Aggregate repository languages by bytes; return top six language names."""
    totals = _language_totals(user, repos, token=token, fetch=fetch, stats=stats)
    ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    return [lang for lang, _ in ranked[:6]]


def fetch_github_data(
    user: str,
    token: str | None = None,
    fetch=fetch_json,
) -> dict:
    """Fetch commits and language books; tolerate partial per-repo failures."""
    repos = list_repos(user, token=token, fetch=fetch)
    if not repos:
        raise DataError(f"no public repos found for {user}")
    stats = {"commits_ok": 0, "langs_ok": 0}
    commits = recent_commits(user, repos, token=token, fetch=fetch, stats=stats)
    totals = _language_totals(user, repos, token=token, fetch=fetch, stats=stats)
    if stats["commits_ok"] + stats["langs_ok"] == 0:
        raise DataError(f"all GitHub repo requests failed for {user}")
    ranked = sorted(totals.items(), key=lambda kv: (-kv[1], kv[0]))
    languages = [lang for lang, _ in ranked[:6]]
    return {
        "commits": commits,
        "languages": languages,
        "language_bytes": {lang: totals[lang] for lang in languages},
    }
