import re
import shutil
import subprocess

import pytest
from conftest import ROOT


def git_init(p):
    subprocess.run(["git", "init", "-q", str(p)], check=True)


def excluded(p):
    f = p / ".git" / "info" / "exclude"
    return f.read_text().splitlines() if f.exists() else []


# ---- installation by `wk init` ------------------------------------------------


def test_placeholders_are_substituted(env):
    env.run("init", "foo", "--bare")
    proj = env.projects / "foo"
    assert (proj / ".dir-locals.el").read_text() == f";; foo in {proj}\n((nil))\n"
    assert (proj / ".envrc").read_text() == "# envrc foo\nsource_up_if_exists\n"


def test_existing_files_are_never_overwritten(env):
    proj = env.projects / "p"
    proj.mkdir()
    (proj / ".envrc").write_text("export SECRET=1\n")
    (proj / ".dir-locals.el").write_text("((nil . ((a . 1))))\n")
    env.run("init", "p", "--bare")
    assert (proj / ".envrc").read_text() == "export SECRET=1\n"
    assert (proj / ".dir-locals.el").read_text() == "((nil . ((a . 1))))\n"


def test_rerun_keeps_user_edits(env):
    env.run("init", "p", "--bare")
    f = env.projects / "p" / ".envrc"
    f.write_text("export EDITED=1\n")
    env.run("init", "p", "--bare")
    assert f.read_text() == "export EDITED=1\n"


def test_missing_template_is_silent_for_new(env, monkeypatch, capsys):
    monkeypatch.setenv("WK_DIR_LOCALS", str(env.root / "nope"))
    monkeypatch.setenv("WK_ENVRC", str(env.root / "nope2"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(env.root / "emptycfg"))
    monkeypatch.setattr(env.wk, "__file__", str(env.root / "elsewhere" / "wk"), raising=False)
    assert env.run("init", "p", "--bare") == 0
    assert not (env.projects / "p" / ".envrc").exists()
    assert "installed" not in capsys.readouterr().err


# ---- lookup order ----------------------------------------------------------------


def test_lookup_order_env_then_xdg_then_shipped(env, monkeypatch, tmp_path):
    t = env.wk.TEMPLATES["envrc"]
    cfgdir = tmp_path / "cfg" / "wk"
    cfgdir.mkdir(parents=True)
    (cfgdir / "envrc").write_text("# from xdg\n")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    assert env.wk.find_template(t) == env.tpl_rc  # env var wins
    monkeypatch.delenv("WK_ENVRC")
    assert env.wk.find_template(t) == cfgdir / "envrc"  # then ~/.config/wk
    (cfgdir / "envrc").unlink()
    assert env.wk.find_template(t) == ROOT / "envrc.template"  # then next to the script


def test_shipped_template_found_through_symlink(env, tmp_path, monkeypatch):
    # `just install` symlinks wk into ~/bin; the template must still be found
    monkeypatch.delenv("WK_ENVRC")
    monkeypatch.delenv("WK_DIR_LOCALS")
    assert env.wk.find_template(env.wk.TEMPLATES["dir-locals"]) == ROOT / "dir-locals.template.el"


def test_xdg_default_is_dot_config(env, monkeypatch):
    monkeypatch.delenv("WK_ENVRC")
    cfg = env.root / "home" / ".config" / "wk"
    cfg.mkdir(parents=True)
    (cfg / "envrc").write_text("# home cfg\n")
    assert env.wk.find_template(env.wk.TEMPLATES["envrc"]) == cfg / "envrc"


# ---- git exclude ------------------------------------------------------------------


def test_installed_files_are_excluded_locally_in_git_repos(env, capsys):
    proj = env.projects / "p"
    git_init(proj)
    assert env.run("init", "p", "--bare", cwd=env.projects) == 0
    assert excluded(proj)[-2:] == ["/.dir-locals.el", "/.envrc"]
    assert "added to .git/info/exclude" in capsys.readouterr().err
    status = subprocess.run(
        ["git", "-C", str(proj), "status", "--porcelain"], capture_output=True, text=True, check=False
    ).stdout
    assert status.strip() == ""


def test_not_excluded_when_already_ignored(env):
    proj = env.projects / "p"
    git_init(proj)
    (proj / ".gitignore").write_text(".envrc\n.dir-locals.el\n")
    env.run("init", "p", "--bare")
    assert not any(l in excluded(proj) for l in ("/.envrc", "/.dir-locals.el"))


def test_not_excluded_when_file_pre_existed(env):
    proj = env.projects / "p"
    git_init(proj)
    (proj / ".envrc").write_text("# tracked maybe\n")
    env.run("init", "p", "--bare")
    assert "/.envrc" not in excluded(proj)
    assert "/.dir-locals.el" in excluded(proj)


@pytest.mark.parametrize("options", [(), ("--bare",)])
def test_init_creates_git_worktree_before_installing_templates(env, options):
    assert env.run("init", "p", *options) == 0
    proj = env.projects / "p"
    root = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=proj, text=True)
    assert root.strip() == str(proj.resolve())
    assert excluded(proj)[-2:] == ["/.dir-locals.el", "/.envrc"]


def test_exclude_file_without_trailing_newline_and_missing_info_dir(env):
    proj = env.projects / "p"
    git_init(proj)
    shutil.rmtree(proj / ".git" / "info")
    env.run("init", "p", "--bare")
    assert excluded(proj) == ["/.dir-locals.el", "/.envrc"]
    # no trailing newline in an existing exclude file
    proj2 = env.projects / "q"
    git_init(proj2)
    (proj2 / ".git" / "info" / "exclude").write_text("*.swp")
    env.run("init", "q", "--bare")
    assert excluded(proj2) == ["*.swp", "/.dir-locals.el", "/.envrc"]


def test_subdir_project_inside_repo_is_not_touched(env):
    repo = env.projects / "repo"
    git_init(repo)
    before = excluded(repo)
    assert env.run("init", "sub", repo / "sub", "--bare") == 0
    assert not (repo / "sub" / ".git").exists()
    assert excluded(repo) == before


# ---- `wk template` -------------------------------------------------------------------


def test_template_command_by_name_cwd_and_dir(env):
    env.run("init", "p", "--bare", "--no-emacs", "--no-envrc")
    proj = env.projects / "p"
    assert env.run("template", "envrc", "p") == 0
    assert (proj / ".envrc").exists()
    (proj / ".envrc").unlink()
    assert env.run("template", "envrc", cwd=proj) == 0
    (proj / ".envrc").unlink()
    assert env.run("template", "envrc", proj) == 0
    assert (proj / ".envrc").read_text() == "# envrc p\nsource_up_if_exists\n"


def test_template_command_for_plain_directory_uses_dirname(env):
    d = env.projects / "plain"
    d.mkdir()
    assert env.run("template", "dir-locals", d) == 0
    assert (d / ".dir-locals.el").read_text().startswith(";; plain in")


def test_template_command_exists_and_force(env, capsys):
    env.run("init", "p", "--bare")
    f = env.projects / "p" / ".envrc"
    f.write_text("mine\n")
    capsys.readouterr()
    assert env.run("template", "envrc", "p") == 0
    assert "already exists" in capsys.readouterr().err and f.read_text() == "mine\n"
    assert env.run("template", "envrc", "p", "--force") == 0
    assert f.read_text() == "# envrc p\nsource_up_if_exists\n"


def test_template_command_errors(env, monkeypatch, capsys):
    assert env.run("template", "envrc", cwd=env.root) == 1  # not in a project
    assert env.run("template", "envrc", "/definitely/not/here") == 1
    monkeypatch.setenv("WK_ENVRC", str(env.root / "nope"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(env.root / "emptycfg"))
    monkeypatch.setattr(env.wk, "__file__", str(env.root / "elsewhere" / "wk"), raising=False)
    env.run("init", "p", "--bare", "--no-envrc")
    assert env.run("template", "envrc", "p") == 1
    assert "no envrc template" in capsys.readouterr().err


def test_template_command_unknown_kind(env):
    with pytest.raises(SystemExit):
        env.run("template", "nonsense")


def test_force_overwrite_does_not_touch_exclude(env):
    proj = env.projects / "p"
    git_init(proj)
    env.run("init", "p", "--bare")
    before = excluded(proj)
    env.run("template", "envrc", "p", "--force")
    assert excluded(proj) == before


# ---- the shipped templates themselves ----------------------------------------------


def render(path, name="proj", d="/tmp/proj"):
    return path.read_text().replace("{{name}}", name).replace("{{dir}}", d)


@pytest.mark.parametrize("fname", ["dir-locals.template.el", "envrc.template"])
def test_shipped_templates_have_only_known_placeholders(fname):
    found = set(re.findall(r"\{\{(\w+)\}\}", (ROOT / fname).read_text()))
    assert found <= {"name", "dir"}


def test_shipped_envrc_is_valid_bash_and_only_sources_parent():
    out = render(ROOT / "envrc.template")
    assert subprocess.run(["bash", "-n"], input=out, text=True, check=False).returncode == 0
    live = [l for l in out.splitlines() if l.strip() and not l.lstrip().startswith("#")]
    assert live == ["source_up_if_exists"]


def test_shipped_dir_locals_is_valid_and_inert(tmp_path):
    if not shutil.which("emacs"):
        pytest.skip("no emacs")
    f = tmp_path / ".dir-locals.el"
    f.write_text(render(ROOT / "dir-locals.template.el"))
    res = subprocess.run(
        [
            "emacs",
            "-Q",
            "--batch",
            "--eval",
            f'(princ (format "%S" (with-temp-buffer (insert-file-contents "{f}") (read (current-buffer)))))',
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert res.stdout == "((nil))"


def test_shipped_dir_locals_documents_every_forge():
    txt = (ROOT / "dir-locals.template.el").read_text()
    for forge in ("github", "gitlab", "gitea", "forgejo", "bitbucket", "sourcehut"):
        assert forge in txt


def test_shipped_envrc_sentry_vars_are_commented_out():
    txt = (ROOT / "envrc.template").read_text()
    for var in ("SENTRY_URL", "SENTRY_ORG", "SENTRY_PROJECT", "SENTRY_AUTH_TOKEN", "EDITOR"):
        assert re.search(rf"^# export {var}=", txt, re.MULTILINE), var
