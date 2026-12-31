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


def language_books(
    user: str,
    repos: list[dict],
    token: str | None = None,
    fetch=fetch_json,
    stats: dict | None = None,
) -> list[str]:
    """Aggregate repository languages by bytes; return top six language names."""
    totals: dict[str, int] = {}
    ok = 0
    for repo in repos:
        name = _repo_name(repo)
        url = f"{API}/repos/{quote(user)}/{quote(name)}/languages"
        try:
            raw = fetch(url, token=token)
        except Exception:
            continue
        ok += 1
        if not isinstance(raw, dict):
            continue
        for lang, size in raw.items():
            totals[str(lang)] = totals.get(str(lang), 0) + int(size or 0)
    if stats is not None:
        stats["langs_ok"] = stats.get("langs_ok", 0) + ok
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
    languages = language_books(user, repos, token=token, fetch=fetch, stats=stats)
    if stats["commits_ok"] + stats["langs_ok"] == 0:
        raise DataError(f"all GitHub repo requests failed for {user}")
    return {"commits": commits, "languages": languages}
