"""Only visible saved conversation text belongs in a project's search results."""

from contextlib import closing
from unicodedata import normalize
from unittest.mock import patch
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import ChatPosition, Project
from test_lineage import run
from test_open_project import AUTH, URL
from test_zonal_preflight_chat import batch
from test_zonal_projection import REQUEST

SEARCH = "/api/chats/search"


def add(db, text, answer="已记录"):
    key = db.create()
    db.save(
        key,
        {"user": text, "answer": answer, "steps": [{"label": "不能作为检索结果"}]},
        expected=ChatPosition(0, 0, None),
    )
    return key


def test_K07_12_K01_04_search_replies_after_restart_without_changing_chat_order(tmp_path):
    path = tmp_path / "三个会话.smartapp"
    app = Service(Project(path))
    # A chat identifier can contain the same digits as a coordinate system.
    with patch("sa_tools.project.uuid4", return_value=UUID("00000000-0000-4547-8000-000000000001")):
        direct = app.db.create()
    assert run(app, direct, REQUEST + "，地块的源坐标系为 EPSG:4547", batch())["current"]
    pending = app.db.create()
    assert run(app, pending, REQUEST, batch())["pending"]
    assert run(app, pending, "宗地坐标系是 ＥＰＳＧ：４５４７")["current"]
    other = add(app.db, "其他地块")
    before = app.db.chats()
    saved = app.db.read(pending)
    assert all(set(chat) == {"id", "label", "head", "updated"} for chat in before)
    assert all("4547" not in normalize("NFKC", chat["label"]) for chat in before)
    db = Project(path)
    result = db.search_chats("  epsg:4547 ")
    assert result["partial"] is False
    hits = result["hits"]
    assert [item["id"] for item in hits] == [pending, direct]
    assert [item["turn"] for item in hits] == [2, 1]
    assert "ＥＰＳＧ：４５４７" in hits[0]["snippet"]
    assert all(hit["part"] == "user" for hit in hits)
    assert db.search_chats("变化面积")["hits"][0]["id"] == pending
    assert db.search_chats("不能作为检索结果")["hits"] == []
    assert db.read(pending) == saved and db.chats() == before
    assert db.chats()[0]["id"] == other


def test_K07_12_long_messages_literal_symbols_and_composed_text(tmp_path):
    db = Project(tmp_path / "会话.smartapp")
    text = "前文" * 60 + "甲区ＡＢＣ％_\n长江" + "末尾" * 60
    key = add(db, text, "实测 Cafe\u0301 地块")
    (item,) = db.search_chats("甲区abc%_")["hits"]
    assert item["id"] == key and "甲区ＡＢＣ％_" in item["snippet"]
    assert len(item["snippet"]) < len(text)
    assert db.search_chats("abcX_")["hits"] == []
    assert db.search_chats("ＣＡＦÉ")["hits"][0]["part"] == "answer"
    assert db.search_chats("末尾实测")["hits"] == []
    assert db.search_chats("　 ") == {"hits": [], "partial": False}


@pytest.mark.parametrize(
    "raw",
    [
        '[{"user":"同名","user":"搜索文字"}]',
        '[{"user":"搜索文字","answer":1}]',
        '[{"user":"搜索文字","answer":"\\ud800"}]',
        '[{"user":"搜索文字"},false]',
        "损坏",
    ],
)
def test_K07_12_K01_05_unreadable_conversation_does_not_hide_other_matches(tmp_path, raw):
    db = Project(tmp_path / "会话.smartapp")
    good = add(db, "搜索文字")
    bad = add(db, "不可读取")
    with closing(db.connect()) as connection, connection:
        connection.execute("UPDATE chats SET entries=? WHERE id=?", (raw, bad))
    result = db.search_chats("搜索文字")
    assert result["partial"]
    assert [item["id"] for item in result["hits"]] == [good]


def test_K07_12_only_current_project_and_visible_message_fields(tmp_path):
    first = create_app(tmp_path, URL, "test")
    add(first.state.service.db, "同一条地名")
    path = tmp_path / "第二份.smartapp"
    db = Project(path)
    key = add(db, "对话", "找到同一条地名")
    app = create_app(tmp_path, URL, "test", project=path)
    with TestClient(app, headers=AUTH) as client:
        response = client.post(SEARCH, json={"text": "同一条地名"})
        assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
        assert response.json() == {
            "partial": False,
            "hits": [{"id": key, "turn": 1, "part": "answer", "snippet": "找到同一条地名"}],
        }
        assert (
            client.post(SEARCH, json={"text": "对话"}, headers={"authorization": ""}).status_code == 403
        )
        for value in ("", "文" * 2001, 123, None):
            assert client.post(SEARCH, json={"text": value}).status_code == 422
        assert client.post(SEARCH, json={"text": "对话", "project": "other"}).status_code == 422


def test_K07_12_keep_original_characters_after_wide_expansions(tmp_path):
    db = Project(tmp_path / "展开.smartapp")
    key = add(db, "㍍" * 65 + "分界浮标" + "半径" * 77)
    result = db.search_chats("界浮")
    (hit,) = result["hits"]
    assert hit["id"] == key and "分界浮标" in hit["snippet"] and "㍍" in hit["snippet"]
    with closing(db.connect()) as connection, connection:
        connection.execute("UPDATE chats SET entries=CAST(x'80' AS TEXT) WHERE id=?", (key,))
    assert db.search_chats("界浮") == {"hits": [], "partial": True}
