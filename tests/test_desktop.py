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
