"""CLI: fetch profile data + weather and render the pixel room GIF."""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.data import DataError, fetch_github_data, fetch_json, get_weather
    from scripts.scene import FRAME_COUNT, SCALE, render_gif, sample_state
else:
    from .data import DataError, fetch_github_data, fetch_json, get_weather
    from .scene import FRAME_COUNT, SCALE, render_gif, sample_state

ISTANBUL = ZoneInfo("Europe/Istanbul")
LOCATIONS = {"ankara": (39.9334, 32.8597)}


def _parse_date(value: object) -> datetime | None:
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ISTANBUL)
    return dt.astimezone(ISTANBUL)


def summarize_activity(commits: list[dict], now: datetime | None = None) -> tuple[bool, int]:
    """Return (has commit in last 24h, activity level 0..3 from recent active days)."""
    now = now or datetime.now(ISTANBUL)
    cutoff24 = now - timedelta(hours=24)
    cutoff7 = now - timedelta(days=7)
    recent = False
    days: set = set()
    for c in commits:
        dt = _parse_date(c.get("date"))
        if dt is None:
            continue
        if dt >= cutoff24:
            recent = True
        if dt >= cutoff7:
            days.add(dt.date())
    return recent, min(3, len(days))


def resolve_location(value: str) -> tuple[float, float]:
    """Resolve a known city name or 'lat,lon' pair to coordinates."""
    raw = value.strip()
    key = raw.lower()
    if key in LOCATIONS:
        return LOCATIONS[key]
    parts = raw.split(",")
    if len(parts) == 2:
        try:
            lat, lon = float(parts[0].strip()), float(parts[1].strip())
        except ValueError:
            pass
        else:
            if -90 <= lat <= 90 and -180 <= lon <= 180:
                return (lat, lon)
    raise DataError(f"unknown location: {value!r} (use Ankara or 'lat,lon')")


def build_state(
    user: str,
    location: str,
    token: str | None,
    mock: bool = False,
    fetch=fetch_json,
    now: datetime | None = None,
) -> dict:
    """Combine GitHub data and live weather into the scene state."""
    if mock:
        return dict(sample_state)
    lat, lon = resolve_location(location)
    now = now or datetime.now(ISTANBUL)
    data = fetch_github_data(user, token=token, fetch=fetch)
    weather = get_weather(lat, lon)
    city = "Ankara" if "," in location else location.strip().title()
    commits = data.get("commits", [])
    recent, activity = summarize_activity(commits, now=now)
    return {
        "city": city,
        "weather": weather,
        "commits": commits,
        "languages": data.get("languages", []),
        "language_bytes": data.get("language_bytes", {}),
        "date": now.astimezone(ISTANBUL).date().isoformat(),
        "recent_commit": recent,
        "activity": activity,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Render the pixel room profile GIF")
    parser.add_argument("--user", default="hereticloner")
    parser.add_argument("--location", default="Ankara")
    parser.add_argument("--out", required=True)
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--frames", type=int, default=FRAME_COUNT)
    parser.add_argument("--scale", type=int, default=SCALE)
    args = parser.parse_args(argv)

    token = os.environ.get("GITHUB_TOKEN") or None
    try:
        state = build_state(args.user, args.location, token, mock=args.mock)
        out = render_gif(state, args.out, frames=args.frames, scale=args.scale)
    except DataError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {out} ({Path(out).stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
