"""The pair report must distinguish an embedded CRS from an explicit fallback."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_zonal import PARAMS, parcels


def no_crs():
    doc = parcels([(0, -20, 40, 0)])
    obj = json.loads(doc.content)
    del obj["crs"]
    doc.content = json.dumps(obj, ensure_ascii=False)
    return doc


def test_K01_03_K18_03_missing_parcel_crs_is_not_silent():
    doc = no_crs()
    original = doc.model_dump()
    inputs = [*pair(), doc]
    reports = [
        execute("rs.check_pair", {"source": 4547, **mode}, inputs)
        for mode in ({"band": 1}, {"grid_only": True})
    ]
    reports.append(execute("rs.zonal", PARAMS, inputs))
    notices = []
    for r in reports:
        assert not r.error
        matching = [s for s in r.notices if "未标注坐标系" in s]
        assert len(matching) == 1 and doc.name in matching[0] and "EPSG:4547" in matching[0]
        notices.append(matching[0])
    assert notices[0] == notices[1] == notices[2]
    assert doc.model_dump() == original
    embedded = execute("rs.zonal", PARAMS, [*pair(), parcels([(0, -20, 40, 0)])])
    assert embedded.result["zonal"] == reports[-1].result["zonal"]
    assert "未标注坐标系" not in str(embedded.notices)


@pytest.mark.parametrize("name", ["rs.zonal", "rs.check_pair"])
def test_K18_03_explain_parcel_crs_conflict_with_both_codes(name):
    doc = parcels([(0, -20, 40, 0)])
    args = {"source": 4546, "band": 1}
    if name == "rs.zonal":
        args["threshold"] = 5
    reply = execute(name, args, [*pair(), doc])
    assert reply.error == "source_conflict" and not reply.result
    assert all(token in reply.notices[0] for token in (doc.name, "EPSG:4546", "EPSG:4547", "不一致"))


def test_K07_03_user_supplied_source_record_survives_inspection_and_edit(tmp_path):
    path = tmp_path / "缺少投影.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    checked = run(app, key, "预检两期影像，第1层，地块源 EPSG:4547", [*pair(), no_crs()])
    assert "未标注坐标系" in str(checked["entries"][-1]["notices"])
    app = Service(Project(path))
    for words in ("阈值5", "阈值改为4"):
        saved = run(app, key, words)["current"]
        assert "未标注坐标系" in str(saved["notices"])
        assert saved["origins"]["source"]["source"] == "user"
        assert saved["origins"]["source"]["turn"] == 1


def test_K18_03_projection_warning_precedes_band_units_and_descriptions():
    files = [scene(labels=("A", "NIR")), scene(labels=("B", "NIR")), no_crs()]
    for name, query in [("rs.check_pair", {"source": 4547, "band": 1}), ("rs.zonal", PARAMS)]:
        report = execute(name, query, files)
        assert not report.error
        notices = " ".join(report.notices)
        assert (
            notices.index("未标注坐标系") < notices.index("未标注波段单位") < notices.index("描述不一致")
        )
