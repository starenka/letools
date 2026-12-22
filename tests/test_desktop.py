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
    if (( ! $# )); then echo "$OUTPUTS"; return; fi
    echo "$@"
    if [[ $3 == --mode && $FAIL_MODE == yes ]]; then return 1; fi
    if [[ $3 != --off && -n $ENABLED ]]; then OUTPUTS=$ENABLED; fi
}
nmcli() { echo "802-11-wireless:test"; }
awesome-client() { cat >/dev/null; echo "$REPLY" >&2; return "${AWESOME_RC:-0}"; }
pkill() { return "${LOCK_RC:-1}"; }
"""


@pytest.mark.parametrize(("command", "preset", "expected"), [
    ("external", "", "--output HDMI-2 --auto\n"),
    ("don", "test=1680x1050", "--output HDMI-2 --mode 1680x1050\n--output eDP-1 --off\n"),
])
def test_monitor_selects_first_external(command, preset, expected):
    result = run_tool("monitor", command, MONITOR_STUBS, MONITOR_WIFI_RES=preset,
                      OUTPUTS="eDP-1 connected 1680x1050+0+0\nHDMI-2 connected\nDP-1 connected",
                      ENABLED="eDP-1 connected 1680x1050+0+0\nHDMI-2 connected 1680x1050+0+0\nDP-1 connected")
    assert result.returncode == 0, result.stderr
    assert result.stdout == expected


def test_monitor_don_without_external_leaves_builtin_on():
    result = run_tool("monitor", "don", MONITOR_STUBS, OUTPUTS="eDP-1 connected\nDP-1 disconnected")
    assert result.returncode != 0 and "no external display" in result.stderr
    assert not result.stdout


def test_monitor_doff_releases_ghost_then_verifies_panel_before_disabling_live_output():
    result = run_tool("monitor", "doff", MONITOR_STUBS, FAIL_MODE="yes",
                      OUTPUTS="DP-1 disconnected primary 1920x1080+0+0\neDP-1 connected\nHDMI-1 connected 3840x2160+0+0",
                      ENABLED="eDP-1 connected primary 1920x1200+0+0\nHDMI-1 connected 3840x2160+0+0")
    assert result.returncode == 0 and "trying --auto" in result.stderr
    assert result.stdout.splitlines() == [
        "--output DP-1 --off",
        "--output eDP-1 --mode 1680x1050 --pos 0x0 --primary",
        "--output eDP-1 --auto --pos 0x0 --primary",
        "--output HDMI-1 --off",
    ]


@pytest.mark.parametrize(("command", "outputs"), [
    ("doff", "HDMI-1 connected 1920x1080+0+0"),
    ("doff", "HDMI-1 connected 1920x1080+0+0\neDP-1 connected"),
    ("don", "eDP-1 connected 1680x1050+0+0\nDP-1 connected"),
])
def test_monitor_does_not_disable_live_output_without_active_replacement(command, outputs):
    result = run_tool("monitor", command, MONITOR_STUBS, OUTPUTS=outputs)
    assert result.returncode != 0 and result.stderr
    assert "--off" not in result.stdout


@pytest.mark.parametrize(("reply", "lock_rc", "error"), [
    ("Error org.freedesktop.DBus.Error.NoReply: disconnected", "1", ""),
    ("Error org.freedesktop.DBus.Error.ServiceUnknown", "0", "Awesome restart failed"),
    ("Error org.freedesktop.DBus.Error.NoReply: disconnected", "3", "lock notification failed"),
])
def test_monitor_restart_status(reply, lock_rc, error):
    result = run_tool("monitor", "don", MONITOR_STUBS, OUTPUTS="DP-1 connected 1920x1080+0+0",
                      AWESOME_RC="1", REPLY=reply, LOCK_RC=lock_rc)
    assert result.returncode == int(bool(error))
    assert error in result.stderr if error else not result.stderr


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
