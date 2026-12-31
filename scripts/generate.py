"""CLI: fetch profile data + weather and render the pixel room GIF."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from scripts.data import DataError, fetch_github_data, fetch_json, get_weather
    from scripts.scene import FRAME_COUNT, SCALE, render_gif, sample_state
else:
    from .data import DataError, fetch_github_data, fetch_json, get_weather
    from .scene import FRAME_COUNT, SCALE, render_gif, sample_state

LOCATIONS = {"ankara": (39.9334, 32.8597)}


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
) -> dict:
    """Combine GitHub data and live weather into the scene state."""
    if mock:
        return dict(sample_state)
    lat, lon = resolve_location(location)
    data = fetch_github_data(user, token=token, fetch=fetch)
    weather = get_weather(lat, lon)
    city = "Ankara" if "," in location else location.strip().title()
    return {
        "city": city,
        "weather": weather,
        "commits": data.get("commits", []),
        "languages": data.get("languages", []),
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
