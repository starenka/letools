#!/usr/bin/env python3
"""Stand-in for `uv` used by the wk tests (no network, no real interpreters).

Understands just what wk calls: venv, init, sync, pip install.
Every call is appended as JSON to $FAKE_UV_LOG.
A package named `failpkg` makes `pip install` fail.
"""

import json
import os
import sys
from pathlib import Path

argv = sys.argv[1:]
log = os.environ.get("FAKE_UV_LOG")
if log:
    with open(log, "a") as f:
        f.write(json.dumps({"argv": argv, "cwd": os.getcwd(), "virtual_env": os.environ.get("VIRTUAL_ENV")}) + "\n")


def opt(name):
    if name in argv:
        i = argv.index(name)
        return argv[i + 1]
    return None


def make_venv(target: Path, version: str):
    (target / "bin").mkdir(parents=True)
    (target / "bin" / "activate").write_text(
        f'VIRTUAL_ENV="{target.resolve()}"\nexport VIRTUAL_ENV\n'
        "deactivate () { unset VIRTUAL_ENV; unset -f deactivate; }\n"
    )
    py = target / "bin" / "python"
    py.write_text("#!/bin/sh\nexit 0\n")
    py.chmod(0o755)
    (target / "pyvenv.cfg").write_text(f"home = /usr/bin\nuv = 0.0.0\nversion_info = {version}\n")


cmd = argv[0] if argv else ""
if cmd == "venv":
    if os.environ.get("FAKE_UV_FAIL_VENV"):
        print("boom: no such interpreter", file=sys.stderr)
        sys.exit(2)
    target = Path(argv[-1])
    make_venv(target, opt("-p") or "3.14")
elif cmd == "sync":
    if not Path("pyproject.toml").exists():
        sys.exit(2)
    make_venv(Path(".venv"), opt("-p") or "3.99")
elif cmd == "init":
    Path("pyproject.toml").write_text('[project]\nname = "x"\nversion = "0"\n')
elif cmd == "pip" and argv[1] == "install":
    py = Path(opt("--python"))
    env = py.parent.parent
    rest = argv[argv.index("--python") + 2 :]
    pkgs = []
    if rest and rest[0] == "-r":
        pkgs = Path(rest[1]).read_text().split()
    else:
        pkgs = rest
    if any(p.startswith("failpkg") for p in pkgs):
        print("error: no matching distribution for failpkg", file=sys.stderr)
        sys.exit(1)
    with open(env / "installed.txt", "a") as f:
        f.write("\n".join(pkgs) + "\n")
else:
    print(f"fake uv: unsupported {argv}", file=sys.stderr)
    sys.exit(3)
