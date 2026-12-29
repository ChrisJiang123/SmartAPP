"""A coordinate check may change after the project was written."""

import json

import pytest
from sa_agent.work import Service
from sa_data import parcels
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_web_vector_extent import EAST, OUTSIDE, request, web_pair


def undeclared(east):
    files = web_pair(east)
    for f in files:
        obj = json.loads(f.content)
        del obj["crs"]
        obj["features"][0]["id"] = "A"
        f.content = json.dumps(obj)
    return files


@pytest.mark.parametrize(("target", "role"), [(3857, "计算"), (3395, "源")])
@pytest.mark.parametrize("remaining", [False, True])
def test_K02_02_K18_03_recheck_saved_parcels_before_packaging(
    tmp_path, monkeypatch, target, role, remaining
):
    path = tmp_path / "已存坐标.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    ref = ProjectRef(app.db.path, key)
    words = request(target)
    invalid = run(app, key, words, undeclared(OUTSIDE))
    assert not invalid["current"] and role + "投影适用区域" in invalid["entries"][-1]["answer"]
    current = run(app, key, words, undeclared(EAST))["current"]
    assert current["version"] == 1
    if remaining:
        current = run(app, key, "导出未覆盖面")["current"]
    command = {"version": current["version"]}
    first = execute("gis.buffer_archive", command, [], workspace=ref)
    assert not first.error and first.result["archive"] and first.result["uncovered"] is remaining
    original = parcels.check_layer
    visited = []

    def stricter(code, items):
        if code == 3857 and items[0].geom_type == "Polygon":
            visited.append(code)
            if not remaining or len(visited) % 2 == 0:
                raise Issue("web_extent")
        return original(code, items)

    app = Service(Project(path))
    with monkeypatch.context() as m:
        m.setattr(parcels, "check_layer", stricter)
        reply = execute("gis.buffer_archive", command, [], workspace=ref)
        assert visited == [3857] * (2 if remaining else 1)
        assert reply.error == "integrity" and not reply.result
        assert len(reply.notices) == 1 and "地块.geojson" in reply.notices[0]
        stopped = run(app, key, "打包缓冲区结果")
        last = stopped["entries"][-1]
        assert "bufferBundle" not in last and stopped["current"] == current
        assert "未打包" in last["answer"] and role + "投影适用区域" in last["answer"]
        assert "地块.geojson" in last["answer"] and "学校.geojson" not in last["answer"]
    assert execute("gis.buffer_archive", command, [], workspace=ref).result == first.result
    assert len(app.db.lineage(key, current["version"])) == current["version"]


def test_K03_04_K02_02_radius_draft_not_saved_if_second_check_fails(tmp_path, monkeypatch):
    app = Service(Project(tmp_path / "修改打包.smartapp"))
    key = app.db.create()
    current = run(app, key, request(3857), undeclared(EAST))["current"]
    original = parcels.check_layer
    visits = []

    def stricter(code, items):
        if code == 3857 and items[0].geom_type == "Polygon":
            visits.append(code)
            if len(visits) == 2:
                raise Issue("web_extent")
        return original(code, items)

    with monkeypatch.context() as m:
        m.setattr(parcels, "check_layer", stricter)
        stopped = run(app, key, "把缓冲区的半径改到 80 米，并导出成果包")
        assert visits == [3857, 3857]
        assert stopped["current"] == current
        latest = stopped["entries"][-1]
        assert (
            "bufferBundle" not in latest
            and "未打包" in latest["answer"]
            and "地块.geojson" in latest["answer"]
        )
    audit = run(app, key, "核对本次对话")["entries"][-1]["audit"]
    assert audit["versions"] == 1 and not audit.get("archiveReferences")
    retry = run(app, key, "把缓冲区的半径改到 80 米，并导出成果包")
    assert retry["current"]["version"] == 2 and retry["current"]["query"]["radius"] == 80
    assert retry["entries"][-1]["bufferBundle"]["version"] == 2
