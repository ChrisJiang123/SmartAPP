"""Export metadata must be available on the exact revision supplying the rows."""

from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import files
from test_lineage import run


def test_GIS_F02_K01_05_parcel_csv_fields_follow_the_selected_revision(tmp_path):
    path = tmp_path / "范围.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, "离水源 500 米以内的地块有哪些", files())["current"]
    second = run(app, key, "我要那个缓冲区分析")["current"]
    third = run(app, key, "只看东侧")["current"]
    fourth = run(app, key, "标题改成“东区, 开放地块”")["current"]
    assert fourth["query"]["title"] == "东区, 开放地块" and fourth["rows"] == third["rows"]
    for index, expected in enumerate((first, second, third, fourth), 1):
        version = Service(Project(path)).db.read(key, index, review=True)["current"]
        assert version == expected
        assert version["version"] == index and version["query"]["radius"] == 500
        assert version["analysis"] == ("near" if index == 1 else "buffer")
        assert version["query"]["side"] == ("all" if index <= 2 else "east")
        assert version["crs"] == first["crs"]
        assert [r["distance"] for r in version["rows"]] == (
            [500] if index == 1 else [500, 700, 900] if index == 2 else [500, 700]
        )
