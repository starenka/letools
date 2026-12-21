import sys
from unittest.mock import Mock

import pytest
from conftest import load_tool


@pytest.mark.parametrize(("value", "calendar"), [
    ("2099-01-02T00:30+02:00", "2099-01-01 22:30:00 UTC"),
    ("2099-01-02T00:30Z", "2099-01-02 00:30:00 UTC"),
    ("2099-01-02T00:30", "2099-01-02 00:30:00"),
])
def test_alarm_calendar(value, calendar, monkeypatch):
    alarm = load_tool("alarm")
    run = Mock()
    monkeypatch.setattr(alarm.subprocess, "run", run)
    monkeypatch.setattr(sys, "argv", ["alarm", value, "test"])
    alarm.main()
    assert f"--on-calendar={calendar}" in run.call_args.args[0]


def test_past_utc_alarm_is_rejected(monkeypatch):
    alarm = load_tool("alarm")
    monkeypatch.setattr(alarm.subprocess, "run", Mock(side_effect=AssertionError("unexpected timer")))
    monkeypatch.setattr(sys, "argv", ["alarm", "2001-01-01T12:00Z", "test"])
    with pytest.raises(SystemExit, match="in the past"):
        alarm.main()
