"""A projection failure after a radius answer must not put the old radius buttons back."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_vector_extent import inputs

DIRECTIONS = "EPSG:4547、EPSG:4548，学校周边2，按地块统计覆盖面积。"
COMPLETE = "源 EPSG:4547，计算投影 EPSG:4548，学校周边200米缓冲区，按地块统计覆盖面积。"


@pytest.mark.parametrize("option", [0, 1])
@pytest.mark.parametrize(
    "correction", ["计算投影 EPSG:4526", "改用计算投影 EPSG:4526", "换成目标坐标系 ＥＰＳＧ：４５２６"]
)
def test_K07_03_K18_02_correct_zone_after_radius_choice(tmp_path, option, correction):
    path = tmp_path / "改投影.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    roles = run(app, key, DIRECTIONS, inputs(4547))["entries"][-1]["options"]
    radii = run(app, key, roles[0])["entries"][-1]["options"]
    stop = run(app, key, radii[option])
    row = stop["entries"][-1]
    assert not row.get("options") and not row.get("radiusOptions")
    assert not stop["current"] and stop["pending"]
    radius = (2, 2000)[option]
    assert row["bufferRequest"]["radius"] == radius
    assert row["pendingOrigins"]["radius"]["quote"] == radii[option]
    for words in ["改用 EPSG:4526", "计算投影 EPSG:4526 或 4547", "目标投影 EPSG:999999"]:
        failed = run(Service(Project(path)), key, words)
        assert not failed["current"] and failed["pending"]
        assert failed["entries"][-1]["bufferRequest"] == row["bufferRequest"]
        assert not failed["entries"][-1].get("options")
    done = run(Service(Project(path)), key, correction)
    out = done["current"]
    assert not done["pending"] and out["version"] == 1
    for field, value, turn in [("source", 4547, 2), ("radius", radius, 3), ("epsg", 4526, 7)]:
        assert out["query"][field] == value
        proof = out["origins"][field]
        assert proof["source"] == "user" and proof["turn"] == turn
        assert proof["quote"] in done["entries"][turn - 1]["user"]


def test_K18_02_K07_03_replace_projection_after_full_request(tmp_path):
    path = tmp_path / "更正.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    failed = run(app, key, COMPLETE, inputs(4547))
    assert failed["pending"] and failed["entries"][-1]["bufferRequest"]["radius"] == 200
    bad = run(app, key, "计算投影 EPSG:4546")
    assert not bad["current"] and "4546" in bad["entries"][-1]["answer"]
    done = run(Service(Project(path)), key, "改用计算投影 EPSG:4526")
    out = done["current"]
    assert out["version"] == 1 and out["query"]["radius"] == 200
    assert out["origins"]["epsg"]["turn"] == 3 and out["origins"]["radius"]["turn"] == 1


def test_K18_02_new_files_do_not_take_a_failed_buffer(tmp_path):
    app = Service(Project(tmp_path / "新的数据.smartapp"))
    key = app.db.create()
    failed = run(app, key, COMPLETE, inputs(4547))
    assert failed["pending"] and not failed["current"]
    result = run(app, key, "源 EPSG:4526，计算投影 EPSG:4547，学校周边300米缓冲区", inputs(4526))
    new = result["current"]
    assert new["query"]["radius"] == 300 and new["query"]["source"] == 4526
    assert all(new["origins"][k]["turn"] == 2 for k in ("source", "epsg", "radius"))
