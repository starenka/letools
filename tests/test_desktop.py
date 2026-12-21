import subprocess

import pytest
from conftest import ROOT


def run_tool(name, command, stubs, **env):
    return subprocess.run(
        ["bash", "--noprofile", "--norc", "-c", stubs + '\nsource "$1" "$2"', "bash", ROOT / name, command],
        env={"PATH": "/usr/bin:/bin", **env}, capture_output=True, text=True, check=False,
    )


MONITOR_STUBS = """
xrandr() {
    if (( $# )); then echo "$@"; else echo "$OUTPUTS"; fi
}
nmcli() { echo "802-11-wireless:test"; }
awesome-client() { cat >/dev/null; }
pkill() { :; }
"""


@pytest.mark.parametrize(("command", "preset", "expected"), [
    ("external", "", "--output HDMI-2 --auto\n"),
    ("don", "test=1680x1050", "--output HDMI-2 --mode 1680x1050\n--output eDP-1 --off\n"),
])
def test_monitor_selects_first_external(command, preset, expected):
    result = run_tool("monitor", command, MONITOR_STUBS, MONITOR_WIFI_RES=preset,
                      OUTPUTS="eDP-1 connected\nHDMI-2 connected\nDP-1 connected")
    assert result.returncode == 0, result.stderr
    assert result.stdout == expected


def test_monitor_don_without_external_leaves_builtin_on():
    result = run_tool("monitor", "don", MONITOR_STUBS, OUTPUTS="eDP-1 connected\nDP-1 disconnected")
    assert result.returncode != 0 and "no external display" in result.stderr
    assert not result.stdout


VOLUME_STUBS = """
pactl() {
    case "$*" in
        "get-default-sink") echo test ;;
        "list short sinks") echo '1 test module RUNNING' ;;
        "list sinks") printf 'Name: test\\nMute: %s\\nVolume: %s\\n' "$MUTED" "$CHANNELS" ;;
        *) echo "$@" ;;
    esac
}
"""


@pytest.mark.parametrize(("command", "muted", "channels", "expected"), [
    ("level", "no", "mono: 32768 / 50% / -18.06 dB", "50%"),
    ("level", "yes", "mono: 32768 / 50% / -18.06 dB", "50M"),
    ("up", "no", "mono: 32768 / 50% / -18.06 dB", "-- set-sink-volume test +2dB"),
    ("level", "no", "front-left: 32768 / 50% / -18 dB, front-right: 65536 / 100% / 0 dB", "100%"),
])
def test_volume_channels(command, muted, channels, expected):
    result = run_tool("volume", command, VOLUME_STUBS, MUTED=muted, CHANNELS=channels)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == expected


def test_volume_up_refuses_unreadable_level():
    result = run_tool("volume", "up", VOLUME_STUBS, MUTED="no", CHANNELS="")
    assert result.returncode != 0 and "cannot read sink volume" in result.stderr
    assert not result.stdout


BRIGHTNESS_STUBS = """
brightnessctl() {
    case "$1" in
        g) echo "$CURRENT" ;;
        m) echo "$MAX" ;;
        *) echo "$@" ;;
    esac
}
"""


@pytest.mark.parametrize(("current", "maximum", "expected"), [
    (50, 255, "-q s 42"),
    (4, 255, "-q s 3"),
    (2, 10, "-q s 1"),
    (100, 10000, ""),
    (50, 10000, ""),
])
def test_brightness_down(current, maximum, expected):
    result = run_tool("brightness", "down", BRIGHTNESS_STUBS, CURRENT=str(current), MAX=str(maximum))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == expected
