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
nmcli() { echo "*:test"; }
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


def test_monitor_unknown_command_reports_usage():
    result = run_tool("monitor", "dno", MONITOR_STUBS)
    assert result.returncode == 2 and "usage: monitor" in result.stderr
    assert not result.stdout


@pytest.mark.parametrize(("networks", "expected"), [
    (":other\n*:Home:Lab", "--mode 1920x1080"),
    (":Home:Lab\n*:unknown", "--auto"),
    ("", "--auto"),
])
def test_monitor_uses_active_ssid_not_profile_name(networks, expected):
    stubs = MONITOR_STUBS + """
    nmcli() {
        case "$*" in
            *"connection show"*) echo "802-11-wireless:profile" ;;
            *"IN-USE,SSID"*"--rescan no") echo "$NETWORKS" ;;
        esac
    }
    """
    result = run_tool("monitor", "external", stubs, OUTPUTS="DP-1 connected 1920x1080+0+0",
                      NETWORKS=networks, MONITOR_WIFI_RES="profile=800x600,Home:Lab=1920x1080")
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == f"--output DP-1 {expected}"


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


WATCH_STUBS = MONITOR_STUBS + r"""
exec 3<<< "$SNAPSHOTS"
sleep() { :; }
udevadm() { echo "UDEV change (drm)"; return "${UDEV_RC:-0}"; }
xrandr() {
    if (( $# )); then echo "$@"; return; fi
    local snapshot
    read -r snapshot <&3 || return 1
    [[ $snapshot != ERROR ]] || return 1
    echo "${snapshot//|/$'\n'}"
}
"""


def test_monitor_watch_retries_handoff_when_another_display_remains():
    snapshots = [
        "HDMI-1 connected 1920x1080+0+0|DP-1 connected",
        "DP-1 connected",
        "DP-1 connected",
        "DP-1 connected",
        "DP-1 connected 1920x1080+0+0",
    ]
    result = run_tool("monitor", "watch", WATCH_STUBS, SNAPSHOTS="\n".join(snapshots))
    assert result.returncode == 0, result.stderr
    assert result.stdout.splitlines() == ["--output DP-1 --auto"] * 2


def test_monitor_watch_query_failure_is_not_an_unplug():
    active = "DP-1 connected 1920x1080+0+0|eDP-1 connected"
    result = run_tool("monitor", "watch", WATCH_STUBS, SNAPSHOTS=f"{active}\nERROR\n{active}", UDEV_RC="7")
    assert "cannot query displays" in result.stderr
    assert result.returncode == 7 and not result.stdout


def test_monitor_watch_undock_restores_panel():
    snapshots = ["DP-1 connected 1920x1080+0+0|eDP-1 connected", "eDP-1 connected",
                 "eDP-1 connected primary 1680x1050+0+0"]
    result = run_tool("monitor", "watch", WATCH_STUBS, SNAPSHOTS="\n".join(snapshots))
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "--output eDP-1 --mode 1680x1050 --pos 0x0 --primary"


def test_monitor_watch_does_not_undo_manual_doff():
    snapshots = ["DP-1 connected 1920x1080+0+0|eDP-1 connected", "DP-1 connected|eDP-1 connected 1680x1050+0+0"]
    result = run_tool("monitor", "watch", WATCH_STUBS, SNAPSHOTS="\n".join(snapshots))
    assert result.returncode == 0 and not result.stdout and not result.stderr


def test_monitor_watch_retries_are_bounded_when_display_stays_dark():
    result = run_tool("monitor", "watch", WATCH_STUBS, SNAPSHOTS="DP-1 connected\n" * 7)
    assert result.stdout.splitlines() == ["--output DP-1 --auto"] * 3
    assert "failed after retries" in result.stderr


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
