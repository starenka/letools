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
