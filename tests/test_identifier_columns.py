"""Follow up on the identifier column after selecting a GeoPackage layer."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gpkg_parcels import inputs, multiple
from test_identifier_source import mixed_keys
from test_lineage import run
from test_parcel_lookup import NEAR

AROUND = "学校周边500米缓冲，面积按公顷显示"


def choose_column(app, key):
    layer = run(app, key, AROUND, [inputs()[0], multiple()])
    assert layer["pending"] and layer["entries"][-1]["choiceKind"] == "gpkg_layer"
    column = run(app, key, "田块")
    assert column["pending"] and column["entries"][-1]["choiceKind"] == "gpkg_id"
    return run(app, key, "宗地号")["current"]


@pytest.mark.parametrize(
    "text",
    [
        "地块“地-001”的编号用的是哪个字段",
        "请查一下第1版的地块“地-001”的编号取自哪一列",
        "“地-001”号地块的编号来自哪个字段",
        '地块"地-001"的编号是哪一列',
        "查看宗地“地-001”编号用了哪一列",
    ],
)
def test_K01_02_K07_03_K07_06_one_selected_column(tmp_path, text):
    app = Service(Project(tmp_path / "选列.smartapp"))
    key = app.db.create()
    first = choose_column(app, key)
    state = run(app, key, text)
    assert state["current"] == first and not state["pending"]
    item = state["entries"][-1]
    assert "“田块”图层，编号字段为“宗地号”" in item["answer"]
    assert "按主键“fid”升序排列，它在第 1 行" in item["answer"]
    assert item["parcelLookup"]["id"] == "地-001" and "options" not in item
    assert run(app, key, "改成50米")["current"]["count"] == 1


def test_K07_06_K18_03_missing_field_and_disallowed_column_edits(tmp_path):
    app = Service(Project(tmp_path / "其他列.smartapp"))
    key = app.db.create()
    first = run(app, key, NEAR, mixed_keys())["current"]
    for words, phrase in [
        ("地块东区的编号是哪个字段", "properties.编号"),
        ("3号地块的编号取自哪列", "临时编号"),
    ]:
        state = run(app, key, words)
        assert state["current"] == first and phrase in state["entries"][-1]["answer"]
    for words in [
        "地块001的编号改用哪列",
        "地块001的编号取自哪列，半径改成800米",
        "地块001的编号改为新列",
        "地块001和地块3的编号用的是哪个字段",
    ]:
        state = run(app, key, words)
        assert state["current"] == first and not state["pending"]
        assert "parcelLookup" not in state["entries"][-1]
