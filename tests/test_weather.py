import json
import sys
from unittest.mock import Mock

import pytest
from conftest import load_tool


@pytest.fixture
def weather(tmp_path, monkeypatch):
    tool = load_tool("weather")
    monkeypatch.setattr(tool, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(tool, "CONFIG_PATH", tmp_path / "weather.toml")
    monkeypatch.setattr(sys, "argv", ["weather"])
    return tool


@pytest.fixture
def forecast(weather, monkeypatch, capsys):
    config = {"location": {"lat": 50, "lon": 14}, "providers": {"open-meteo": {"cache_interval": 300}}}
    monkeypatch.setattr(weather, "load_config", lambda: config)
    provider = Mock(return_value={"current": {"temp_c": 5}, "hourly": []})
    monkeypatch.setitem(weather.PROVIDERS, "open-meteo", provider)
    assert weather.main() == 0
    capsys.readouterr()
    provider.side_effect = OSError("offline")
    return config["location"]


@pytest.mark.parametrize("change", [{"lat": 51}, {"lon": 15}, {"timezone": "UTC"}])
def test_different_location_rejects_fresh_and_stale_cache(weather, forecast, change, capsys):
    forecast.update(change)
    assert weather.main() == 1
    out, err = capsys.readouterr()
    assert not out and "offline" in err


def test_matching_location_reuses_fresh_and_stale_cache(weather, forecast, capsys):
    forecast.update(query="new label", timezone="Europe/Prague")
    assert weather.main() == 0
    assert json.loads(capsys.readouterr().out)["stale"] is False
    sys.argv.append("--force")
    assert weather.main() == 0
    assert json.loads(capsys.readouterr().out)["stale"] is True
