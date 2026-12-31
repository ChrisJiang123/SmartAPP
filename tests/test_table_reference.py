"""Distance and parcel key lookups need the same point-table conversion as the map."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_cli import invoke
from test_csv_points import table
from test_gis import files
from test_lineage import run
from test_parcel_lookup import NEAR, parcel
from test_site_columns import SELECTION, sites


def drinking_water(**settings):
    return table(
        "点号,北坐标,东坐标,EPSG,备注\n甲,3300000,499600,4547,不带出\n乙,3300000,500000,4547,不带出",
        **settings,
    )


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.parametrize("codec", ["utf-8-sig", "gb18030"])
def test_K01_02_K03_06_K07_06_K18_03_keep_the_saved_point_order(tmp_path, reverse, codec):
    path = tmp_path / "水源点表.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    water = drinking_water(encoding=codec, codec=None if codec == "utf-8-sig" else codec)
    inputs = [water, files()[1]]
    first = run(app, key, NEAR, inputs[::-1] if reverse else inputs)["current"]
    assert first["version"] == 1 and first["rows"][0]["distance"] == 500
    args = {"parcel_id": "0", "measurement": "distance", "site_label": "水源"}
    reply = parcel(app, key, **args)
    assert reply.error is None and reply.result["referenceFeature"] == 2
    assert reply.result["referenceFile"] == {"name": "水源点.csv", "position": 2 if reverse else 1}
    assert reply.result["segment"]["reference"] == {"east": 500000, "north": 3300000}
    assert "不带出" not in str(reply)
    code, out = invoke(
        "project.parcels", "--project", str(path), "--chat", key, "--params", json.dumps(args)
    )
    assert code == 0 and out["results"][0]["result"] == reply.result
    result = run(app, key, "地块0离水源多远")
    assert result["current"] == first and not result["pending"]
    assert "到水源的最近距离为 500 米" in result["entries"][-1]["answer"]
    assert "水源点.csv”中的第 2 个地物" in result["entries"][-1]["answer"]
    origin = parcel(app, key, parcel_id="0", identifier_source=True)
    assert origin.result["identifierSource"]["position"] == (1 if reverse else 2)


def test_K01_04_K07_03_K07_06_read_the_users_column_choices_after_reopen(tmp_path):
    path = tmp_path / "学校坐标列.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    initial = run(app, key, "学校周边500米缓冲", [sites(), files()[1]])
    assert initial["pending"]
    for choice in SELECTION.values():
        final = run(app, key, choice)
    assert final["current"]["rows"][0]["distance"] == 500
    app = Service(Project(path))
    result = run(app, key, "地块0离学校多远")
    assert result["current"] == final["current"] and not result["pending"]
    item = result["entries"][-1]
    assert "最近距离为 500 米" in item["answer"] and "学校.csv" in item["answer"]
    assert "保留,原文" not in str(item)
    assert run(app, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 1
