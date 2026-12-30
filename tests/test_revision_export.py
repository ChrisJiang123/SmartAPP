"""Revise a single buffer parameter and prepare its reproducible delivery in one turn."""

import hashlib
import io
import zipfile

import pytest
from fastapi.testclient import TestClient
from sa_agent.intent import parse
from sa_server.api import create_app
from sa_spec.models import Issue
from test_lineage import run
from test_uncovered import dataset

REVISIONS = [
    ("把刚才的缓冲半径改成 100 米，其他条件不变，重新统计并导出。", 100, "亩"),
    ("把缓冲区的半径改到 80 米，并导出成果包", 80, "亩"),
    ("把半径改成 25.5 m，重新统计并导出 ZIP", 25.5, "亩"),
    ("把覆盖面积换算成平方千米，重新统计并导出。", 10, "平方公里"),
    ("面积换算为 KM^2，再导出 ZIP", 10, "平方公里"),
]


@pytest.mark.parametrize(("text", "radius", "unit"), REVISIONS)
def test_K18_02_K03_04_prepared_revision(tmp_path, text, radius, unit):
    app = create_app(tmp_path, "http://testserver", "local")
    service = app.state.service
    k = service.db.create()
    first = run(service, k, "半径10米缓冲区，面积按亩显示", dataset())["current"]
    reply = run(service, k, text)
    state = reply["current"]
    assert state["version"] == 2 and state["dataset"] == first["dataset"]
    assert state["displayUnit"] == unit and state["query"]["radius"] == radius
    package = reply["entries"][-1]["bufferBundle"]
    assert package["version"] == 2
    assert reply["entries"][-1]["answer"].count("。") <= 3
    assert "archive" not in package and "archive" not in state
    assert run(service, k, "撤销")["current"] == first
    assert run(service, k, "重做")["current"] == state
    next_step = run(service, k, "半径改为12米")
    assert "bufferBundle" not in next_step["entries"][-1]
    assert next_step["current"]["version"] == 3
    reopened = create_app(tmp_path, "http://testserver", "local")
    audit = run(reopened.state.service, k, "核对本次对话")["entries"][-1]["audit"]
    assert audit["archiveReferences"] == 1 and audit["versions"] == 3
    with TestClient(reopened, headers={"authorization": "Bearer local"}) as c:
        url = f"/api/chats/{k}/version/2/buffer"
        b = c.get(url, params={"sha256": package["sha256"]}).raise_for_status().content
        assert hashlib.sha256(b).hexdigest() == package["sha256"]
        with zipfile.ZipFile(io.BytesIO(b)) as bundle:
            assert sorted(bundle.namelist()) == ["coverage.gpkg", "parcels.csv"]


def test_K03_04_no_partial_change_on_package_failure(tmp_path, monkeypatch):
    service = create_app(tmp_path, "http://testserver", "local").state.service
    k = service.db.create()
    first = run(service, k, "半径10米缓冲区", dataset())["current"]
    prior = run(service, k, "改成20米")["current"]
    assert run(service, k, "撤销")["current"] == first

    # Patch the defining module. Command handlers import the writer on demand.
    from sa_data import result_archive

    attempted = False

    def fail(*args, **kw):
        nonlocal attempted
        attempted = True
        raise Issue("integrity")

    monkeypatch.setattr(result_archive, "buffer_package", fail)
    state = run(service, k, "半径改成30米，并导出成果包")
    assert attempted
    assert state["current"] == first and "bufferBundle" not in state["entries"][-1]
    assert run(service, k, "重做")["current"] == prior


@pytest.mark.parametrize(
    "text",
    [
        "改成100米，不要导出",
        "修改投影并导出成果包",
        "半径改到50米并导出给别人",
        "半径改为1 00米并导出",
        "面积改用英亩，再导出",
        "改成一公里，删除数据再导出",
        "面积改为亩，半径改到80米并导出",
        "半径改到20米并导出第1版",
        "改为亩并另存为指定路径",
    ],
)
def test_K03_05_no_implicit_export(text):
    with pytest.raises(Issue):
        parse(
            text, {"radius": 500, "export_uncovered": False, "unit": "m", "side": "all", "title": "甲"}
        )
