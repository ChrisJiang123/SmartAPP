"""A question about what changed can include the numbers in the first turn."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels

PLAIN = ["看看这两张图哪里变了", "帮我找出前后两幅影像哪里变了", "请看一下两景卫星图哪里变了"]


@pytest.mark.parametrize("question", PLAIN)
@pytest.mark.parametrize(
    "initial,reply",
    [
        ("第１层，阈值５", ""),
        ("阈值５，第１层", ""),
        ("第１层", "阈值５"),
        ("阈值５", "第１层"),
    ],
)
@pytest.mark.parametrize("zoned", [False, True])
def test_K07_03_K18_02_plain_request_with_explicit_values(tmp_path, question, initial, reply, zoned):
    path = tmp_path / "两图.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    batch = pair()
    words = question + "，" + initial
    if zoned:
        batch.append(parcels([(0, -20, 10, 0)]))
        words += "，按地块统计变化面积，地块源 EPSG:4547"
    state = run(app, key, words, batch)
    if reply:
        assert state["pending"] and not state["current"] and state["entries"][-1]["pairPending"]
        state = run(Service(Project(path)), key, reply)
    current = state["current"]
    assert current and current["version"] == 1 and current["count"] == 2
    assert current["query"]["band"] == 1 and current["query"]["threshold"] == 5
    assert state["entries"][0]["user"] == words
    assert ("zonal" in current) == zoned
    if zoned:
        assert current["zonal"]["inside"]["area"] == 100
        assert current["origins"]["source"]["turn"] == 1
    for name, quote in [("threshold", "阈值５"), ("band", "第１层")]:
        source = current["origins"][name]
        assert source["turn"] == (2 if reply == quote else 1) and source["quote"] == quote


@pytest.mark.parametrize(
    "extra",
    [
        "，只算增加的像元",
        "，排除北边",
        "，第２层",
        "，阈值６",
        "，按村统计",
        "，地块源EPSG:4547",
        "，忽略无效像元的边界",
    ],
)
def test_K07_03_plain_request_does_not_consume_extra_conditions(tmp_path, extra):
    app = Service(Project(tmp_path / "附加.smartapp"))
    state = run(app, app.db.create(), PLAIN[0] + "，第１层，阈值５" + extra, pair())
    assert not state["current"] and not state["entries"][-1].get("pairPending")
