"""Search spans refer to real code points in the original message, never its HTML."""

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_tools.project import Project
from test_conversation_search import SEARCH, add
from test_open_project import AUTH, URL


@pytest.mark.parametrize(
    ("text", "query", "expected"),
    [
        ("😊 宗地坐标系是 ＥＰＳＧ：４５４７。", "epsg:4547", "ＥＰＳＧ：４５４７"),
        ("📌 " + "道路" * 220 + "地块、源ＥＰＳＧ：４５４７。", "源epsg", "源ＥＰＳＧ"),
        ("半径 200 平方米，另有 200 平方米", "半径 200 平方米", "半径 200 平方米"),
        ("Straße 北侧", "STRASSE", "Straße"),
        ("坐标 Cafe\u0301 附近", "fé", "fe\u0301"),
        ("前缀㍍，新图", "メー", "㍍"),
        ("甲㍍，乙区", "甲メ", "甲㍍"),
        ("附件㍍，在此处查找", "在此处", "在此处"),
    ],
)
def test_K07_12_original_spelling_of_normalized_hit(tmp_path, text, query, expected):
    db = Project(tmp_path / "定位.smartapp")
    add(db, text)
    (hit,) = db.search_chats(query, locate=True)["hits"]
    start, end = hit["offsets"]
    assert text[start:end] == expected
    assert start == text.index(expected) and end == start + len(expected)
    assert "offsets" not in db.search_chats(query)["hits"][0]


def test_K07_12_locate_only_the_matched_reply(tmp_path):
    app = create_app(tmp_path, URL, "test")
    key = add(app.state.service.db, "查看来源", "地块内变化面积为 200 平方米，增加 1 个像元。")
    with TestClient(app, headers=AUTH) as client:
        data = client.post(SEARCH, json={"text": "为 200 平方米", "locate": True}).json()
        (hit,) = data["hits"]
        assert hit["id"] == key and hit["part"] == "answer"
        start, end = hit["offsets"]
        assert hit["snippet"][start:end] == "为 200 平方米"
