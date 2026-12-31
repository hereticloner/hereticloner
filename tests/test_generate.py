import pytest

from scripts.data import DataError
from scripts.generate import build_state, main, resolve_location


def test_resolve_location():
    assert resolve_location("Ankara") == (39.9334, 32.8597)
    assert resolve_location("39.5, 32.8") == (39.5, 32.8)
    with pytest.raises(DataError):
        resolve_location("Atlantis")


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
