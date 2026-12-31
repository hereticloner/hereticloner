import subprocess
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from scripts.data import DataError
from scripts.generate import build_state, main, resolve_location, summarize_activity


def test_resolve_location():
    assert resolve_location("Ankara") == (39.9334, 32.8597)
    assert resolve_location("39.5, 32.8") == (39.5, 32.8)
    with pytest.raises(DataError):
        resolve_location("Atlantis")


def test_summarize_activity():
    now = datetime(2026, 12, 31, 12, 0, tzinfo=ZoneInfo("Europe/Istanbul"))
    commits = [
        {"date": "2026-12-31T09:00:00Z"},
        {"date": "2026-12-30T09:00:00Z"},
        {"date": "2026-12-28T09:00:00Z"},
        {"date": "2026-12-01T09:00:00Z"},
    ]
    recent, activity = summarize_activity(commits, now=now)
    assert recent is True
    assert activity == 3
    old_recent, old_activity = summarize_activity([{"date": "2026-11-01T09:00:00Z"}], now=now)
    assert old_recent is False
    assert old_activity == 0


def test_build_state_includes_activity_fields(monkeypatch):
    import scripts.generate as g
    from scripts.scene import sample_state

    monkeypatch.setattr(g, "resolve_location", lambda loc: (39.9334, 32.8597))
    monkeypatch.setattr(
        g,
        "fetch_github_data",
        lambda *a, **k: {
            "commits": [{"message": "x", "date": "2026-12-31T09:00:00Z"}],
            "languages": ["Python"],
            "language_bytes": {"Python": 100},
        },
    )
    monkeypatch.setattr(
        g,
        "get_weather",
        lambda *a, **k: {
            "temp_c": -1,
            "category": "clear",
            "is_day": True,
            "phase": "day",
            "sunrise": None,
            "sunset": None,
        },
    )
    state = g.build_state("u", "Ankara", None, now=datetime(2026, 12, 31, 12, 0, tzinfo=ZoneInfo("Europe/Istanbul")))
    assert state["date"] == "2026-12-31"
    assert state["recent_commit"] is True
    assert state["activity"] == 1
    assert state["language_bytes"] == {"Python": 100}


def test_main_mock_writes_gif(tmp_path):
    out = tmp_path / "room.gif"
    assert main(["--mock", "--out", str(out), "--frames", "2", "--scale", "1"]) == 0
    assert out.exists() and out.stat().st_size > 1000


def test_main_data_error_returns_1_without_file(tmp_path, monkeypatch, capsys):
    import scripts.generate as g

    def boom(*a, **k):
        raise DataError("github down")

    monkeypatch.setattr(g, "fetch_github_data", boom)
    out = tmp_path / "room.gif"
    assert main(["--user", "u", "--out", str(out)]) == 1
    assert not out.exists()
    assert "github down" in capsys.readouterr().err


def test_script_runs_directly(tmp_path):
    out = tmp_path / "room.gif"
    root = Path(__file__).resolve().parent.parent
    proc = subprocess.run(
        [sys.executable, str(root / "scripts" / "generate.py"), "--mock", "--out", str(out), "--frames", "1", "--scale", "1"],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr
    assert out.exists()
