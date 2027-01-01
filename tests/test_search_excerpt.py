"""A result preview and the opened message must point to the same literal characters."""

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_tools.project import Project
from test_conversation_search import SEARCH, add
from test_open_project import AUTH, URL


@pytest.mark.parametrize(
    "original,query",
    [
        ("A" + " " * 78 + "B", "a" + " " * 78 + "b"),
        ("北侧" * 32 + "Ａ１０", "北侧" * 32 + "a10"),
        ("测点Ａ１０", "测点a10"),
        ("Straße", "STRASSE"),
        ("㍍", "メー"),
        ("fe\u0301", "FÉ"),
        ("📌界址", "📌界址"),
        ("…交界…", "…交界…"),
    ],
)
@pytest.mark.parametrize("prefix", ["", "第 1 组📍", "北侧道路，" * 22 + "📍"])
def test_K07_12_exact_span_in_body_and_excerpt(tmp_path, original, query, prefix):
    db = Project(tmp_path / "原文.smartapp")
    text = prefix + original + "，向东核对附近的原始测点。" * 18
    key = add(db, text)
    (hit,) = db.search_chats(query, locate=True)["hits"]
    assert hit["id"] == key and hit["part"] == "user"
    assert original in hit["snippet"]
    start, end = hit["offsets"]
    pos, stop = hit["snippetOffsets"]
    assert text[start:end] == hit["snippet"][pos:stop] == original
    assert start == len(prefix)
    assert hit["snippet"][:pos] == ("…" if len(prefix) > 10 else "") + prefix[-10:]
    assert hit["snippet"].endswith("…")
    assert len(hit["snippet"]) < len(text)
    (plain,) = db.search_chats(query)["hits"]
    assert plain["snippet"] == hit["snippet"]
    assert "offsets" not in plain and "snippetOffsets" not in plain


def test_K07_12_excerpt_on_current_project_after_reopen(tmp_path):
    app = create_app(tmp_path, URL, "test")
    label = "南侧界址点" * 15 + "００１"
    answer = f"已找到源点“{label}”。"
    key = add(app.state.service.db, "查看点号", answer)
    reopened = create_app(tmp_path, URL, "test")
    with TestClient(reopened, headers=AUTH) as client:
        response = client.post(SEARCH, json={"text": label, "locate": True})
        assert response.status_code == 200
        (hit,) = response.json()["hits"]
        assert hit["id"] == key and hit["turn"] == 1 and hit["part"] == "answer"
        left, right = hit["snippetOffsets"]
        assert hit["snippet"][left:right] == label
        before, after = hit["offsets"]
        assert answer[before:after] == label
