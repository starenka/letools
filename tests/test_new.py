import pytest


def test_new_creates_dir_venv_registry_and_dirlocals(env, capsys):
    assert env.run("init", "foo") == 0
    proj = env.projects / "foo"
    assert (proj / ".venv" / "bin" / "activate").is_file()
    assert env.registry() == {"foo": str(proj)}
    assert (proj / ".dir-locals.el").read_text() == f";; foo in {proj}\n((nil))\n"
    assert (proj / ".envrc").read_text() == "# envrc foo\nsource_up_if_exists\n"
    call = env.uv_calls()[0]
    assert call["argv"] == ["venv", "-p", "3.14", ".venv"]
    assert call["cwd"] == str(proj)


def test_new_python_option_and_env_default(env, monkeypatch):
    env.run("init", "a", "-p", "3.12")
    assert env.uv_calls()[-1]["argv"][:3] == ["venv", "-p", "3.12"]
    monkeypatch.setenv("WK_PYTHON", "3.13")
    env.run("init", "b")
    assert env.uv_calls()[-1]["argv"][:3] == ["venv", "-p", "3.13"]


def test_new_without_name_uses_cwd(env):
    proj = env.projects / "here"
    proj.mkdir()
    assert env.run("init", cwd=proj) == 0
    assert env.registry() == {"here": str(proj)}
    assert (proj / ".venv").is_dir()


def test_new_name_dot_dir_registers_existing_dir(env):
    proj = env.projects / "existing"
    proj.mkdir()
    (proj / "keep.txt").write_text("x")
    assert env.run("init", "ex", ".", cwd=proj) == 0
    assert env.registry() == {"ex": str(proj)}
    assert (proj / "keep.txt").read_text() == "x"


def test_new_explicit_dir(env, tmp_path):
    d = tmp_path / "elsewhere" / "deep"
    assert env.run("init", "e", d) == 0
    assert env.registry() == {"e": str(d)}
    assert (d / ".venv").is_dir()


def test_init_creates_missing_parents_and_infers_name(env):
    assert env.run("init", "some projects/nested/foo/") == 0
    project = env.projects / "some projects/nested/foo"
    assert env.registry() == {"foo": str(project)}
    assert (project / ".venv/bin/activate").is_file()
    assert (project / ".git").is_dir()


def test_inferred_name_conflict_does_not_create_parents(env, capsys):
    assert env.run("init", "foo", "--bare") == 0
    assert env.run("init", "nested/foo", "--bare") == 1
    assert "already registered" in capsys.readouterr().err
    assert not (env.projects / "nested").exists()


def test_init_parent_is_a_file(env, capsys):
    (env.projects / "file").write_text("keep")
    assert env.run("init", "file/foo", "--bare") == 1
    assert "cannot create" in capsys.readouterr().err
    assert env.registry() == {}


def test_new_bare_has_no_venv_no_uv_but_gets_templates(env):
    assert env.run("init", "docs", "--bare") == 0
    proj = env.projects / "docs"
    assert proj.is_dir()
    assert not (proj / ".venv").exists()
    assert (proj / ".dir-locals.el").exists() and (proj / ".envrc").exists()
    assert env.uv_calls() == []
    assert env.registry() == {"docs": str(proj)}


def test_bare_conflicts_with_python_options(env, capsys):
    assert env.run("init", "x", "--bare", "-p", "3.12") == 1
    assert "--bare" in capsys.readouterr().err
    assert not (env.projects / "x").exists()


def test_existing_venv_is_kept_and_only_registered(env):
    proj = env.projects / "old"
    env.wk_make_venv(proj / ".venv", "3.11")
    assert env.run("init", "old", cwd=env.projects) == 0
    assert env.uv_calls() == []
    assert env.registry() == {"old": str(proj)}
    assert (proj / ".dir-locals.el").exists()


def test_rerun_is_idempotent(env):
    assert env.run("init", "foo") == 0
    before = (env.projects / "foo" / ".dir-locals.el").read_text()
    assert env.run("init", "foo") == 0
    assert len([c for c in env.uv_calls() if c["argv"][0] == "venv"]) == 1
    assert (env.projects / "foo" / ".dir-locals.el").read_text() == before


def test_missing_git_does_not_register_project(env, monkeypatch, capsys):
    monkeypatch.setenv("PATH", str(env.root / "bin"))
    assert env.run("init", "p", "--bare") == 1
    assert "`git` not found" in capsys.readouterr().err
    assert env.registry() == {}
    assert not (env.projects / "p").exists()


def test_broken_parent_repository_does_not_create_nested_repo(env, capsys):
    (env.projects / ".git").write_text("gitdir: missing\n")
    assert env.run("init", "p", "--bare") == 1
    assert "cannot check Git repository" in capsys.readouterr().err
    assert env.registry() == {}
    assert not (env.projects / "p").exists()


def test_name_conflict_refused_before_creating_anything(env, capsys, tmp_path):
    env.run("init", "foo")
    other = tmp_path / "other"
    assert env.run("init", "foo", other) == 1
    assert "already registered" in capsys.readouterr().err
    assert not other.exists()


def test_force_repoints(env, tmp_path):
    env.run("init", "foo")
    other = tmp_path / "other"
    assert env.run("init", "foo", other, "--force") == 0
    assert env.registry() == {"foo": str(other)}


@pytest.mark.parametrize("bad", ["a b", "", ".last", "nested/bad name"])
def test_invalid_names(env, bad, capsys):
    assert env.run("init", bad, "--bare") == 1
    assert "invalid project name" in capsys.readouterr().err


def test_explicit_name_cannot_be_a_path(env, capsys):
    assert env.run("init", "a/b", "project", "--bare") == 1
    assert "invalid project name" in capsys.readouterr().err
    assert not (env.projects / "project").exists()


def test_dirs_with_dots_in_name_are_fine(env):
    assert env.run("init", "caluj.starenka.net", "--bare") == 0


def test_init_runs_uv_init_only_without_pyproject(env):
    env.run("init", "p", "--init")
    argvs = [c["argv"] for c in env.uv_calls()]
    assert ["init", "--bare", "--no-workspace", "-p", "3.14"] in argvs
    # with pyproject present: no init, uv sync is used instead
    proj = env.projects / "q"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("[project]\nname='q'\n")
    env.run("init", "q", "--init")
    argvs = [c["argv"] for c in env.uv_calls() if c["cwd"] == str(proj)]
    assert not any(a[0] == "init" for a in argvs)


def test_pyproject_triggers_uv_sync_with_python(env):
    proj = env.projects / "q"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("[project]\nname='q'\n")
    env.run("init", "q", "-p", "3.13")
    argvs = [c["argv"] for c in env.uv_calls()]
    assert argvs[0] == ["sync", "-p", "3.13"]
    assert (proj / ".venv" / "bin" / "activate").exists()


def test_no_sync_uses_plain_venv(env):
    proj = env.projects / "q"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("[project]\nname='q'\n")
    env.run("init", "q", "--no-sync")
    assert env.uv_calls()[0]["argv"][0] == "venv"


def test_python_version_file_is_respected(env):
    proj = env.projects / "q"
    proj.mkdir()
    (proj / ".python-version").write_text("3.12\n")
    env.run("init", "q")
    assert env.uv_calls()[0]["argv"] == ["venv", ".venv"]


def test_explicit_python_beats_python_version_file(env):
    proj = env.projects / "q"
    proj.mkdir()
    (proj / ".python-version").write_text("3.12\n")
    env.run("init", "q", "-p", "pypy")
    assert env.uv_calls()[0]["argv"] == ["venv", "-p", "pypy", ".venv"]


def test_install_and_requirements(env, tmp_path):
    req = tmp_path / "reqs.txt"
    req.write_text("flask==3.0\n")
    env.run("init", "p", "--install", "requests", "rich", "-r", req)
    proj = env.projects / "p"
    assert (proj / ".venv" / "installed.txt").read_text().split() == ["flask==3.0", "requests", "rich"]
    inst = [c["argv"] for c in env.uv_calls() if c["argv"][:2] == ["pip", "install"]]
    assert all(a[2] == "--python" and a[3] == str(proj / ".venv" / "bin" / "python") for a in inst)


def test_failed_install_rolls_back_created_things(env, capsys):
    assert env.run("init", "p", "--install", "failpkg") == 1
    assert not (env.projects / "p").exists()
    assert env.registry() == {}


def test_failed_venv_creation_rolls_back(env, monkeypatch, capsys):
    monkeypatch.setenv("FAKE_UV_FAIL_VENV", "1")
    assert env.run("init", "p") == 1
    assert "boom" not in capsys.readouterr().out
    assert not (env.projects / "p").exists()
    assert env.registry() == {}


def test_rollback_keeps_preexisting_dir_and_venv(env, monkeypatch):
    proj = env.projects / "p"
    proj.mkdir()
    (proj / "f").write_text("x")
    assert env.run("init", "p", "--install", "failpkg") == 1
    assert (proj / "f").exists()
    assert not (proj / ".venv").exists()  # created by us -> removed


def test_venv_dir_that_is_not_a_venv_is_refused(env, capsys):
    proj = env.projects / "p"
    (proj / ".venv").mkdir(parents=True)
    assert env.run("init", "p") == 1
    assert "not a virtualenv" in capsys.readouterr().err
    assert (proj / ".venv").is_dir()


def test_path_exists_as_file(env, capsys):
    (env.projects / "p").write_text("x")
    assert env.run("init", "p") == 1
    assert "not a directory" in capsys.readouterr().err


def test_no_emacs_and_no_envrc_flags(env):
    env.run("init", "p", "--no-emacs")
    assert not (env.projects / "p" / ".dir-locals.el").exists()
    assert (env.projects / "p" / ".envrc").exists()
    env.run("init", "q", "--no-envrc")
    assert (env.projects / "q" / ".dir-locals.el").exists()
    assert not (env.projects / "q" / ".envrc").exists()


def test_missing_uv_is_a_clean_error(env, monkeypatch, capsys):
    monkeypatch.setenv("WK_UV", "/nonexistent/uv")
    assert env.run("init", "p") == 1
    assert "not found" in capsys.readouterr().err
    assert not (env.projects / "p").exists()


def test_last_file_written_and_readable(env, capsys):
    env.run("init", "p", "--bare")
    capsys.readouterr()
    assert env.run("last") == 0
    assert capsys.readouterr().out.strip() == "p"
    assert env.run("last", "--clear") == 0
    assert env.run("last") == 1


def test_init_passes_python_so_requires_python_matches(env):
    env.run("init", "p", "-p", "3.13", "--init")
    assert ["init", "--bare", "--no-workspace", "-p", "3.13"] in [c["argv"] for c in env.uv_calls()]


def test_pyproject_without_python_choice_lets_uv_pick(env):
    proj = env.projects / "q"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("[project]\nname='q'\nrequires-python='<3.12'\n")
    env.run("init", "q")
    assert env.uv_calls()[0]["argv"] == ["sync"]  # no forced -p 3.14 (would conflict with requires-python)


def test_tool_only_pyproject_gets_plain_venv_not_sync(env):
    proj = env.projects / "q"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("[tool.ruff]\nline-length = 100\n")
    env.run("init", "q")
    assert env.uv_calls()[0]["argv"] == ["venv", "-p", "3.14", ".venv"]


def test_broken_pyproject_is_treated_as_not_a_project(env):
    proj = env.projects / "q"
    proj.mkdir()
    (proj / "pyproject.toml").write_text("this is [not toml")
    assert env.run("init", "q") == 0
    assert env.uv_calls()[0]["argv"][0] == "venv"


def test_virtual_env_does_not_leak_into_uv(env, monkeypatch):
    monkeypatch.setenv("VIRTUAL_ENV", "/some/other/venv")
    env.run("init", "p")
    assert all(c["virtual_env"] is None for c in env.uv_calls())


@pytest.mark.parametrize("shell", ["zsh", "bash"])
def test_old_init_zsh_is_not_a_project(env, shell, capsys):
    assert env.run("init", shell) == 1
    assert f"wk setup {shell}" in capsys.readouterr().err
    assert env.registry() == {} and not (env.projects / shell).exists()


def test_name_derived_from_dotdir_keeps_leading_dot(env, tmp_path, monkeypatch):
    d = tmp_path / ".emacs.d"
    d.mkdir()
    monkeypatch.chdir(d)
    assert env.run("init", "--bare") == 0
    assert env.registry() == {".emacs.d": str(d)}


def test_lone_path_is_a_dir(env, tmp_path):
    d = tmp_path / ".emacs.d"
    d.mkdir()
    assert env.run("init", str(d), "--bare") == 0
    assert env.registry() == {".emacs.d": str(d)}
