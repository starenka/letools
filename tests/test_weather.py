import json
import sys
from datetime import timedelta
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


def test_incomplete_aladin_runs_fall_back_to_last_forecast(weather, monkeypatch, capsys):
    location = {"lat": 50, "lon": 14, "timezone": "UTC"}
    monkeypatch.setattr(weather, "load_config", lambda: {"provider": "aladin", "location": location})
    weather.save_cache("aladin", location, "Prague", {"current": {"temp_c": 8}}, "10:00")

    def partial_run(param, run_dt):
        if param == "SURFSNOWFALL":
            raise OSError("not published")
        return weather.CACHE_DIR / param

    monkeypatch.setattr(weather, "_aladin_ensure_cached", partial_run)
    monkeypatch.setattr(weather, "_aladin_series", Mock(side_effect=AssertionError("incomplete run")))
    assert weather.main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["stale"] and result["current"]["temp_c"] == 8


@pytest.mark.parametrize(("last_step", "hours"), [(72, 12), (42, 2), (40, 0)])
def test_old_aladin_run_needs_complete_intervals_from_now(weather, monkeypatch, last_step, hours):
    def runs(now):
        yield now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=40)

    def series(path, lat, lon, limit):
        param, start = path
        base = 273.15 if param == "CLSTEMPERATURE" else 0
        return [(i, start + timedelta(hours=i), base + i) for i in range(min(limit, last_step + 1))]

    monkeypatch.setattr(weather, "_aladin_run_candidates", runs)
    monkeypatch.setattr(weather, "_aladin_ensure_cached", lambda param, start: (param, start))
    monkeypatch.setattr(weather, "_aladin_series", series)
    if not hours:
        with pytest.raises(OSError, match="current hour"):
            weather.fetch_aladin(50, 14, "UTC", {})
        return
    result = weather.fetch_aladin(50, 14, "UTC", {})
    assert result["current"]["temp_c"] == 40
    assert len(result["hourly"]) == hours
    assert result["hourly"][-1]["precip_mm"] == 1


def test_open_meteo_pairs_start_temperature_with_end_precipitation(weather, monkeypatch):
    data = {
        "current": {"time": "2026-12-21T23:15", "temperature_2m": 3, "precipitation": 0},
        "hourly": {
            "time": ["2026-12-21T22:00", "2026-12-21T23:00", "2026-12-22T00:00"],
            "temperature_2m": [5, 4, 1],
            "precipitation_probability": [0, 10, 70],
            "precipitation": [0, 0, 2],
            "snowfall": [0, 0, 0.1],
        },
    }
    monkeypatch.setattr(weather, "http_get_json", Mock(return_value=data))
    result = weather.fetch_open_meteo(50, 14, "UTC", {})
    assert result["hourly"] == [
        {"time": "23", "temp_c": 4, "precip_prob_pct": 70, "precip_mm": 2, "snow_mm": 1}
    ]
    assert result["current"]["temp_c"] == 3


def test_provider_added_at_root_when_config_starts_with_location(weather):
    weather.CONFIG_PATH.write_text("# local settings\n[location]\nlat = 50\nlon = 14\n")
    for provider in ("aladin", "open-meteo"):
        assert weather.cmd_provider(provider, weather.load_config()) == 0
        assert weather.load_config() == {"provider": provider, "location": {"lat": 50, "lon": 14}}
    assert "# local settings" in weather.CONFIG_PATH.read_text()
