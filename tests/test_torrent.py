import sys
from unittest.mock import Mock

import pytest
from conftest import load_tool


@pytest.fixture
def torrent(monkeypatch):
    monkeypatch.setitem(sys.modules, "httpx", Mock())
    tool = load_tool("torrent")
    monkeypatch.setattr(tool, "fetch", lambda cfg, url: b"new")
    return tool


@pytest.mark.parametrize(("url", "name"), [
    ("file.torrent?f=Other%20file.torrent&x=1", "Other file.torrent"),
    ("dir/My%20file.torrent?ref=123", "My file.torrent"),
    ("download?id=123", "download.torrent"),
])
def test_fetch_filename(torrent, tmp_path, capsys, url, name):
    assert torrent.cmd_fetch({}, f"https://example.org/{url}", tmp_path) == 0
    assert capsys.readouterr().out == f"{tmp_path / name}\n"
    assert (tmp_path / name).read_bytes() == b"new"


def test_fetch_skips_existing_files(torrent, tmp_path, capsys):
    for name in ("a.torrent", "a-1.torrent"):
        (tmp_path / name).write_bytes(b"original")
    assert torrent.cmd_fetch({}, "https://example.org/a.torrent", tmp_path) == 0
    assert capsys.readouterr().out == f"{tmp_path / 'a-2.torrent'}\n"
    assert (tmp_path / "a-2.torrent").read_bytes() == b"new"
    assert (tmp_path / "a.torrent").read_bytes() == (tmp_path / "a-1.torrent").read_bytes() == b"original"
