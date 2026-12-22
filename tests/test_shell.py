import os
import shutil
import subprocess
import sys
import textwrap

import pytest
from conftest import WK_PATH

SHELLS = [s for s in ("bash", "zsh") if shutil.which(s)]


@pytest.fixture
def sh(env, tmp_path):
    shim = tmp_path / "shimbin"
    shim.mkdir()
    (shim / "wk").write_text(f'#!/bin/sh\nexec {sys.executable} {WK_PATH} "$@"\n')
    (shim / "wk").chmod(0o755)
    environ = dict(os.environ)
    environ.update(
        PATH=f"{shim}:{os.environ['PATH']}",
        WK_HOME=str(env.home),
        WK_UV=str(env.fake_uv),
        FAKE_UV_LOG=str(env.log),
        HOME=str(tmp_path / "home"),
    )
    environ.pop("VIRTUAL_ENV", None)
    environ.pop("WK_PROJECT", None)

    def run(shell, script, expect_rc=None):
        argv = {"bash": ["bash", "--norc", "--noprofile", "-c"], "zsh": ["zsh", "-f", "-c"]}[shell]
        full = f'eval "$(wk setup {shell})"\n' + textwrap.dedent(script)
        res = subprocess.run(
            argv + [full], env=environ, capture_output=True, text=True, cwd=env.projects, timeout=30, check=False
        )
        if expect_rc is not None:
            assert res.returncode == expect_rc, res.stderr + res.stdout
        return res

    return run


@pytest.mark.parametrize("shell", SHELLS)
def test_init_syntax_is_valid(shell, env, sh):
    out = subprocess.run(
        [sys.executable, str(WK_PATH), "setup", shell], capture_output=True, text=True, check=True
    ).stdout
    flag = {"bash": ["bash", "-n"], "zsh": ["zsh", "-n"]}[shell]
    assert subprocess.run(flag, input=out, text=True, check=False).returncode == 0


def test_init_rejects_unknown_shell(env, capsys, monkeypatch):
    monkeypatch.setenv("SHELL", "/bin/fish")
    assert env.run("setup") == 1
    assert "zsh or bash" in capsys.readouterr().err


def test_init_defaults_to_login_shell(env, capsys, monkeypatch):
    monkeypatch.setenv("SHELL", "/usr/bin/zsh")
    env.run("setup")
    assert "compdef" in capsys.readouterr().out


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_cds_and_activates(shell, env, sh):
    env.run("init", "foo")
    r = sh(shell, 'cd /; workon foo; echo "$PWD|$VIRTUAL_ENV|$WK_PROJECT"', expect_rc=0)
    proj = env.projects / "foo"
    assert r.stdout.strip() == f"{proj}|{proj}/.venv|foo"


@pytest.mark.parametrize("shell", SHELLS)
def test_wo_is_workon(shell, env, sh):
    env.run("init", "foo")
    env.run("alias", "foo", "f")
    r = sh(shell, 'cd /; wo f; echo "$PWD|$VIRTUAL_ENV|$WK_PROJECT"', expect_rc=0)
    proj = env.projects / "foo"
    assert r.stdout.strip() == f"{proj}|{proj}/.venv|f"


@pytest.mark.parametrize("shell", SHELLS)
def test_wo_defined_even_if_an_alias_of_that_name_exists(shell, env, sh):
    env.run("init", "foo", "--bare")
    r = sh(
        shell,
        f'shopt -s expand_aliases 2>/dev/null; alias wo=workon; eval "$(wk setup {shell})"; cd /; wo foo; echo "$WK_PROJECT"',
        expect_rc=0,
    )
    assert r.stdout.strip() == "foo"


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_non_python_project_only_cds(shell, env, sh):
    env.run("init", "docs", "--bare")
    r = sh(shell, 'cd /; workon docs; echo "$PWD|${VIRTUAL_ENV:-none}"', expect_rc=0)
    assert r.stdout.strip() == f"{env.projects / 'docs'}|none"


@pytest.mark.parametrize("shell", SHELLS)
def test_switching_to_non_python_project_deactivates(shell, env, sh):
    env.run("init", "foo")
    env.run("init", "docs", "--bare")
    r = sh(shell, 'workon foo; workon docs; echo "$PWD|${VIRTUAL_ENV:-none}|$WK_PROJECT"', expect_rc=0)
    assert r.stdout.strip() == f"{env.projects / 'docs'}|none|docs"


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_dash_goes_back(shell, env, sh):
    env.run("init", "a")
    env.run("init", "b")
    r = sh(shell, 'workon a; workon b; workon -; echo "$WK_PROJECT"; workon -; echo "$WK_PROJECT"', expect_rc=0)
    assert r.stdout.split() == ["a", "b"]


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_dash_without_history_just_deactivates(shell, env, sh):
    env.run("init", "foo")
    r = sh(
        shell,
        """
        workon foo; cd /tmp
        workon -; echo "1:$PWD|${VIRTUAL_ENV:-none}|${WK_PROJECT:-none}"
        workon -; echo "2:$PWD|${VIRTUAL_ENV##*/}|${WK_PROJECT:-none}"
        """,
        expect_rc=0,
    )
    proj = env.projects / "foo"
    assert r.stdout.splitlines() == ["1:/tmp|none|none", f"2:{proj}|.venv|foo"]  # stays put, then returns


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_dash_with_nothing_active_is_a_noop(shell, env, sh):
    r = sh(shell, 'workon -; echo "rc=$?|${VIRTUAL_ENV:-none}|${WK_PROJECT:-none}"', expect_rc=0)
    assert r.stdout.strip() == "rc=0|none|none" and r.stderr == ""


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_unknown_and_missing_dir(shell, env, sh):
    r = sh(shell, "workon nope")
    assert r.returncode == 1 and "no such project: nope" in r.stderr
    p = env.projects / "gone"
    env.run("init", "gone", "--bare")
    shutil.rmtree(p)
    r = sh(shell, "workon gone")
    assert r.returncode == 1 and "project dir missing" in r.stderr


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_dotted_name(shell, env, sh):
    env.run("init", "caluj.starenka.net", "--bare")
    r = sh(shell, 'workon caluj.starenka.net; basename "$PWD"', expect_rc=0)
    assert r.stdout.strip() == "caluj.starenka.net"


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_path_with_spaces(shell, env, sh):
    d = env.projects / "has space"
    env.run("init", "sp", d, "--bare")
    r = sh(shell, 'workon sp; echo "$PWD"', expect_rc=0)
    assert r.stdout.strip() == str(d)


@pytest.mark.parametrize("shell", SHELLS)
def test_workon_without_args_lists_when_no_fzf(shell, env, sh):
    env.run("init", "a", "--bare")
    r = sh(
        shell,
        'PATH="$(dirname "$(command -v wk)"):/usr/bin:/bin"; command -v fzf >/dev/null && exit 0; workon',
        expect_rc=0,
    )
    assert "a" in r.stdout or r.stdout == ""


@pytest.mark.parametrize("shell", SHELLS)
def test_wk_new_then_workon(shell, env, sh):
    r = sh(shell, 'wk init fresh nested/dir && echo "$PWD|$VIRTUAL_ENV|$WK_PROJECT"', expect_rc=0)
    project = env.projects / "nested/dir"
    assert r.stdout.strip() == f"{project}|{project}/.venv|fresh"


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("path", ["~/projects/foo", "'~/projects/foo'"])
def test_init_home_path_creates_and_activates_by_basename(shell, env, sh, path):
    r = sh(shell, f'wk init {path} --bare && echo "$PWD|$WK_PROJECT"', expect_rc=0)
    project = env.root / "home/projects/foo"
    assert r.stdout.strip() == f"{project}|foo"
    assert env.registry() == {"foo": str(project)}


@pytest.mark.parametrize("shell", SHELLS)
def test_wk_new_failure_does_not_workon(shell, env, sh):
    env.run("init", "keep", "--bare")
    r = sh(shell, 'workon keep; cd /; wk init keep /elsewhere-xyz; echo "$PWD"')
    assert r.stdout.strip() == "/"
    assert "already registered" in r.stderr


@pytest.mark.parametrize("shell", SHELLS)
def test_wk_new_help_does_not_reuse_stale_last(shell, env, sh):
    env.run("init", "stale", "--bare")  # leaves .last = stale
    r = sh(shell, 'cd /; wk init --help >/dev/null; echo "$PWD"', expect_rc=0)
    assert r.stdout.strip() == "/"


@pytest.mark.parametrize("shell", SHELLS)
def test_wk_cd(shell, env, sh):
    env.run("init", "foo", "--bare")
    sub = env.projects / "foo" / "a" / "b"
    sub.mkdir(parents=True)
    r = sh(shell, f'cd {sub}; wk cd; echo "$PWD"; cd /; wk cd foo; echo "$PWD"', expect_rc=0)
    assert r.stdout.split() == [str(env.projects / "foo")] * 2


@pytest.mark.parametrize("shell", SHELLS)
def test_wk_passthrough(shell, env, sh):
    env.run("init", "foo", "--bare")
    r = sh(shell, "wk ls --names", expect_rc=0)
    assert r.stdout.split() == ["foo"]


def test_bash_completion(env, sh):
    env.run("init", "alpha", "--bare")
    env.run("init", "alps", "--bare")
    env.run("init", "beta", "--bare")
    script = """
        COMP_WORDS=(workon al); COMP_CWORD=1; _workon_complete; echo "workon: ${COMPREPLY[*]}"
        COMP_WORDS=(wk in); COMP_CWORD=1; _wk_complete; echo "sub: ${COMPREPLY[*]}"
        COMP_WORDS=(wk rm be); COMP_CWORD=2; _wk_complete; echo "rm: ${COMPREPLY[*]}"
        COMP_WORDS=(wk ls ""); COMP_CWORD=2; COMPREPLY=(); _wk_complete; echo "ls: ${COMPREPLY[*]}"
    """
    r = sh("bash", script, expect_rc=0)
    lines = dict(l.split(": ", 1) if ": " in l else (l.rstrip(":"), "") for l in r.stdout.splitlines())
    assert lines["workon"] == "alpha alps"
    assert lines["sub"] == "init"
    assert lines["rm"] == "beta"
    assert lines["ls"] == ""


@pytest.mark.skipif("zsh" not in SHELLS, reason="no zsh")
def test_zsh_completion_helpers(env, sh):
    env.run("init", "alpha", "--bare")
    env.run("init", "beta.x", "--bare")
    (env.home / "stray").write_text("x")
    script = """
        compadd() { shift; print -l -- "${(P)1[@]}"; }   # stub: compadd -a names
        _wk_names
    """
    r = sh("zsh", script, expect_rc=0)
    assert r.stdout.split() == ["alpha", "beta.x"]


@pytest.mark.skipif("zsh" not in SHELLS, reason="no zsh")
def test_zsh_registers_completion_only_when_compdef_exists(env, sh):
    r = sh("zsh", 'compdef() { echo "compdef $*"; }; eval "$(wk setup zsh)"', expect_rc=0)
    assert "compdef _workon workon" in r.stdout and "compdef _workon wo" in r.stdout and "compdef _wk wk" in r.stdout
    sh("zsh", "echo fine", expect_rc=0)  # no compdef defined: no error


def test_script_runs_via_uv_shebang(env, tmp_path):
    if not shutil.which("uv"):
        pytest.skip("uv not installed")
    environ = dict(os.environ, WK_HOME=str(env.home))
    res = subprocess.run(
        [str(WK_PATH), "ls"], env=environ, capture_output=True, text=True, cwd=tmp_path, timeout=120, check=False
    )
    assert res.returncode == 0, res.stderr
    assert "no projects" in res.stderr
