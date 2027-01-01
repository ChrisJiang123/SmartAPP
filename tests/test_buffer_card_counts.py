"""A row in the footprint table need not have positive coverage."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import files
from test_lineage import run


def test_GIS_F02_K07_06_K11_03_card_uses_selected_and_covered_counts(tmp_path):
    app = Service(Project(tmp_path / "相切.smartapp"))
    key = app.db.create()
    near = run(app, key, "离水源 500 米以内的地块有哪些", files())["current"]
    assert near["analysis"] == "near" and near["count"] == len(near["rows"]) == 1
    assert near["rows"][0]["distance"] == 500
    all_rows = run(app, key, "我要那个缓冲区分析")["current"]
    assert all_rows["analysis"] == "buffer" and all_rows["count"] == 0
    assert [r["distance"] for r in all_rows["rows"]] == [500, 700, 900]
    assert all(r["covered"] == 0 and r["remaining"] == r["area"] for r in all_rows["rows"])
    east = run(app, key, "只看东侧")["current"]
    assert east["count"] == 0 and [r["id"] for r in east["rows"]] == ["0", "1"]
    wider = run(app, key, "改成800米")["current"]
    assert wider["count"] == 2 and len(wider["rows"]) == 2
    assert all(r["covered"] > 0 for r in wider["rows"])
    assert run(app, key, "撤销")["current"] == east
    assert run(app, key, "撤销")["current"] == all_rows
