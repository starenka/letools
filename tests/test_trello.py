import sys
from unittest.mock import MagicMock, Mock

import pytest
from conftest import load_tool


@pytest.fixture
def trello(monkeypatch):
    httpx = MagicMock()
    monkeypatch.setitem(sys.modules, "httpx", httpx)
    return load_tool("trello"), httpx.Client.return_value.__enter__.return_value


def response(data):
    return Mock(status_code=200, json=Mock(return_value=data))


def test_comments_page_by_oldest_action_and_sort_chronologically(trello):
    tool, client = trello
    actions = [{"id": str(i), "date": f"{i:04d}"} for i in range(1001)]
    client.get.side_effect = [response({}), response(actions[:0:-1]), response(actions[1::-1])]
    card = tool.fetch("card", "key", "token")
    assert client.get.call_args.kwargs["params"]["before"] == "1"
    assert card["comments"] == actions


def test_repeated_full_page_aborts(trello):
    tool, client = trello
    page = response([{"id": str(i), "date": str(i)} for i in range(1000)])
    client.get.side_effect = [response({}), page, page]
    with pytest.raises(SystemExit, match="repeated page"):
        tool.fetch("card", "key", "token")


def test_interrupted_download_leaves_no_partial_file_on_retry(trello, tmp_path):
    tool, client = trello
    card = {"id": "card", "attachments": [{"id": "a", "file_name": "notes.txt", "is_upload": True}]}
    stream = client.stream.return_value.__enter__.return_value
    stream.status_code = 200

    def interrupted():
        yield b"partial"
        raise OSError("disconnected")

    stream.iter_bytes.return_value = interrupted()
    with pytest.raises(OSError, match="disconnected"):
        tool.download(card, tmp_path, "key", "token")
    assert not list(tmp_path.iterdir())
    stream.iter_bytes.return_value = [b"complete"]
    assert tool.download(card, tmp_path, "key", "token") == [tmp_path / "notes.txt"]
    assert (tmp_path / "notes.txt").read_bytes() == b"complete"


def test_download_preserves_file_created_during_transfer(trello, tmp_path):
    tool, client = trello
    card = {"id": "card", "attachments": [{"id": "a", "file_name": "notes.txt", "is_upload": True}]}
    stream = client.stream.return_value.__enter__.return_value
    stream.status_code = 200

    def chunks():
        yield b"first"
        assert not (tmp_path / "notes.txt").exists()
        (tmp_path / "notes.txt").write_bytes(b"other")
        yield b"second"

    stream.iter_bytes.return_value = chunks()
    assert tool.download(card, tmp_path, "key", "token") == [tmp_path / "notes-1.txt"]
    assert (tmp_path / "notes.txt").read_bytes() == b"other"
    assert (tmp_path / "notes-1.txt").read_bytes() == b"firstsecond"
