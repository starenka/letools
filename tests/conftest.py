import importlib.util
import json
import os
import stat
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WK_PATH = ROOT / "wk"


def load_tool(name):
    loader = SourceFileLoader(f"{name}_under_test", str(ROOT / name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = mod  # dataclasses need this
    loader.exec_module(mod)
    return mod


@pytest.fixture(scope="session")
def wkmod():
    return load_tool("wk")


class Env:
    def __init__(self, root: Path, wk):
        self.root = root
        self.wk = wk
        self.home = root / "wkhome"
        self.projects = root / "proj"
        self.projects.mkdir()
        self.log = root / "uv.log"
        self.fake_uv = root / "bin" / "uv"
        (root / "bin").mkdir()
        self.fake_uv.write_text(f'#!/bin/sh\nexec {sys.executable} {ROOT / "tests" / "fake_uv.py"} "$@"\n')
        self.fake_uv.chmod(self.fake_uv.stat().st_mode | stat.S_IEXEC)

    def uv_calls(self):
        if not self.log.exists():
            return []
        return [json.loads(l) for l in self.log.read_text().splitlines()]

    def run(self, *argv, cwd=None):
        old = Path.cwd()
        if cwd:
            os.chdir(cwd)
        try:
            return self.wk.main([str(a) for a in argv])
        finally:
            os.chdir(old)

    def registry(self):
        return {n: str(p) for n, p in self.wk.reg_entries().items()}

    @staticmethod
    def wk_make_venv(v: Path, version="3.14"):
        """A fake uv-style venv at V."""
        (v / "bin").mkdir(parents=True)
        (v / "bin" / "activate").write_text(f'VIRTUAL_ENV="{v}"\n')
        (v / "bin" / "python").write_text("#!/bin/sh\n")
        (v / "bin" / "python").chmod(0o755)
        (v / "pyvenv.cfg").write_text(f"uv = 0.1\nversion_info = {version}\n")


@pytest.fixture
def env(tmp_path, monkeypatch, wkmod):
    e = Env(tmp_path, wkmod)
    monkeypatch.setenv("WK_HOME", str(e.home))
    monkeypatch.setenv("WK_UV", str(e.fake_uv))
    monkeypatch.setenv("FAKE_UV_LOG", str(e.log))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.delenv("WK_PYTHON", raising=False)
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    e.tpl_dl = tmp_path / "tpl-dir-locals.el"
    e.tpl_dl.write_text(";; {{name}} in {{dir}}\n((nil))\n")
    e.tpl_rc = tmp_path / "tpl-envrc"
    e.tpl_rc.write_text("# envrc {{name}}\nsource_up_if_exists\n")
    monkeypatch.setenv("WK_DIR_LOCALS", str(e.tpl_dl))
    monkeypatch.setenv("WK_ENVRC", str(e.tpl_rc))
    monkeypatch.delenv("WK_PROJECT", raising=False)
    (tmp_path / "home").mkdir()
    monkeypatch.chdir(e.projects)
    return e
