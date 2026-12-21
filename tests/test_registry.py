import os
import shutil

import pytest


def mk(env, name, bare=True):
    env.run("init", name, "--bare" if bare else "--no-emacs")
    return env.projects / name


def test_ls_empty(env, capsys):
    assert env.run("ls") == 0
    assert "no projects" in capsys.readouterr().err


def test_ls_names_only_and_table(env, capsys):
    mk(env, "b")
    mk(env, "a", bare=False)
    capsys.readouterr()
    env.run("ls", "--names")
    assert capsys.readouterr().out.split() == ["a", "b"]
    env.run("ls")
    out = capsys.readouterr().out
    lines = out.splitlines()
    assert lines[0].split() == ["NAME", "PATH", "PYTHON", "STATE"]
    assert lines[1].split()[0] == "a" and "3.14" in lines[1] and lines[1].rstrip().endswith("ok")
    assert lines[2].split()[0] == "b" and lines[2].rstrip().endswith("ok (no venv)")


def test_ls_reports_states(env, capsys):
    p = mk(env, "gone")
    shutil.rmtree(p)
    q = mk(env, "py")
    (q / "pyproject.toml").write_text("")
    capsys.readouterr()
    env.run("ls")
    out = capsys.readouterr().out
    assert "missing-dir" in out and "no-venv" in out


def test_ls_ignores_dotfiles_and_regular_files(env, capsys):
    mk(env, "a")
    (env.home / "stray.txt").write_text("x")
    capsys.readouterr()
    env.run("ls", "--names")
    assert capsys.readouterr().out.split() == ["a"]


def test_path_by_name_env_and_cwd(env, capsys, monkeypatch):
    p = mk(env, "a")
    sub = p / "src" / "deep"
    sub.mkdir(parents=True)
    capsys.readouterr()
    env.run("path", "a")
    assert capsys.readouterr().out.strip() == str(p)
    env.run("path", cwd=sub)
    assert capsys.readouterr().out.strip() == str(p)
    monkeypatch.setenv("WK_PROJECT", "a")
    env.run("path", cwd=env.root)
    assert capsys.readouterr().out.strip() == str(p)


def test_path_outside_project_errors(env, capsys):
    mk(env, "a")
    assert env.run("path", cwd=env.root) == 1
    assert "not inside" in capsys.readouterr().err


def test_path_unknown(env, capsys):
    assert env.run("path", "nope") == 1
    assert "no such project" in capsys.readouterr().err


def test_deepest_project_wins(env, capsys):
    outer = mk(env, "outer")
    inner = outer / "sub"
    inner.mkdir()
    env.run("init", "inner", inner, "--bare")
    capsys.readouterr()
    env.run("path", cwd=inner)
    assert capsys.readouterr().out.strip() == str(inner)


def test_sibling_with_common_prefix_not_matched(env, capsys):
    mk(env, "app")
    other = env.projects / "app2"
    other.mkdir()
    assert env.run("path", cwd=other) == 1


def test_show(env, capsys):
    env.run("init", "a")
    p = env.projects / "a"
    capsys.readouterr()
    assert env.run("show", "a") == 0
    out = capsys.readouterr().out
    assert f"path:    {p}" in out and "python:  3.14" in out


def test_rename(env):
    p = mk(env, "a")
    assert env.run("rename", "a", "b") == 0
    assert env.registry() == {"b": str(p)}


def test_rename_conflict_and_invalid(env, capsys):
    mk(env, "a")
    mk(env, "b")
    assert env.run("rename", "a", "b") == 1
    assert env.run("rename", "a", "a b") == 1
    assert env.run("rename", "zzz", "c") == 1
    assert set(env.registry()) == {"a", "b"}


@pytest.mark.parametrize("command", ["rename", "alias"])
def test_last_name_is_reserved_even_when_marker_is_absent(env, command, capsys):
    project = mk(env, "a")
    assert env.run("last", "--clear") == 0
    assert env.run(command, "a", ".last") == 1
    assert "reserved" in capsys.readouterr().err
    assert env.registry() == {"a": str(project)}


def test_rm_keeps_project(env):
    p = mk(env, "a", bare=False)
    assert env.run("rm", "a") == 0
    assert env.registry() == {}
    assert (p / ".venv").is_dir()


def test_rm_venv_deletes_only_dot_venv(env):
    p = mk(env, "a", bare=False)
    (p / "src.py").write_text("x")
    assert env.run("rm", "a", "--venv") == 0
    assert not (p / ".venv").exists()
    assert (p / "src.py").exists()


@pytest.mark.parametrize("marker", [None, "pyvenv.cfg", "bin/activate"])
def test_rm_venv_refuses_unrecognized_directory(env, capsys, marker):
    p = mk(env, "a")
    venv = p / ".venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "notes").write_text("keep")
    if marker:
        (venv / marker).touch()
    assert env.run("rm", "a", "--venv") == 1
    assert "refusing to delete" in capsys.readouterr().err
    assert (venv / "notes").read_text() == "keep"
    assert env.registry() == {"a": str(p)}


def test_rm_venv_symlink_only_unlinks(env, tmp_path):
    p = env.projects / "a"
    p.mkdir()
    real = tmp_path / "realvenv"
    real.mkdir()
    (real / "f").write_text("x")
    (p / ".venv").symlink_to(real)
    env.run("init", "a", ".", "--bare", cwd=p)
    env.run("rm", "a", "--venv")
    assert (real / "f").exists()
    assert not (p / ".venv").is_symlink()


def test_rm_unknown(env):
    assert env.run("rm", "nope") == 1


def test_registry_entries_are_absolute_symlinks(env):
    mk(env, "a")
    link = env.home / "a"
    assert link.is_symlink() and os.path.isabs(os.readlink(link))


def test_relative_dir_is_made_absolute(env):
    env.run("init", "r", "sub/dir", "--bare")
    assert env.registry()["r"] == str(env.projects / "sub" / "dir")


def test_doctor_clean(env, capsys):
    mk(env, "a", bare=False)
    capsys.readouterr()
    assert env.run("doctor") == 0


def test_doctor_finds_problems(env, capsys):
    gone = mk(env, "gone")
    shutil.rmtree(gone)
    py = mk(env, "py")
    (py / "pyproject.toml").write_text("")
    broken = mk(env, "broken", bare=False)
    (broken / ".venv" / "bin" / "python").unlink()
    moved = mk(env, "moved", bare=False)
    (moved / ".venv" / "bin" / "activate").write_text('VIRTUAL_ENV="/somewhere/else"\n')
    (env.home / "junk").write_text("x")
    capsys.readouterr()
    assert env.run("doctor") == 1
    out = capsys.readouterr().out
    for needle in (
        "gone: project dir missing",
        "py: python-looking project without .venv",
        "broken: .venv has a dangling",
        "moved: .venv was created at a different path",
        "junk: not a registry symlink",
    ):
        assert needle in out, needle


def test_alias_registers_second_name(env, capsys):
    p = mk(env, "a")
    assert env.run("alias", "a", "b") == 0
    assert env.registry() == {"a": str(p), "b": str(p)}
    assert env.run("alias", "a", "b") == 0  # same dir again: no-op
    capsys.readouterr()
    env.run("show", "a")
    assert "aliases: b" in capsys.readouterr().out


def test_alias_errors(env):
    mk(env, "a")
    mk(env, "c")
    assert env.run("alias", "a", "c") == 1  # taken by another dir
    assert env.run("alias", "a", "a b") == 1  # invalid name
    assert env.run("alias", "nope", "d") == 1  # unknown project


def test_rm_one_alias_keeps_the_other(env):
    p = mk(env, "a")
    env.run("alias", "a", "b")
    assert env.run("rm", "a") == 0
    assert env.registry() == {"b": str(p)}


def test_rm_venv_refused_while_aliases_share_it(env):
    p = mk(env, "a", bare=False)
    env.run("alias", "a", "b")
    assert env.run("rm", "a", "--venv") == 1
    assert (p / ".venv").is_dir() and set(env.registry()) == {"a", "b"}
    env.run("rm", "b")
    assert env.run("rm", "a", "--venv") == 0
    assert not (p / ".venv").exists()


def test_alias_taken_message_has_no_force_hint(env, capsys):
    mk(env, "a")
    mk(env, "c")
    capsys.readouterr()
    env.run("alias", "a", "c")
    err = capsys.readouterr().err
    assert "already registered" in err and "--force" not in err


def test_ls_names_empty_prints_nothing(env, capsys):
    env.run("ls", "--names")
    assert capsys.readouterr().out == ""


def test_bare_wk_prints_help(env, capsys):
    assert env.run() == 0
    out = capsys.readouterr().out
    assert "usage: wk" in out and "workon" in out and "SUPPRESS" not in out
    for cmd in ("setup", "init", "ls", "alias", "doctor"):
        assert cmd in out
