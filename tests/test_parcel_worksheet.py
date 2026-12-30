"""Direct and clarified comparisons should produce identical maps and separate citations."""

from io import BytesIO
from zipfile import ZipFile

from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_parcel_clarification import AMBIGUOUS
from test_zonal_preflight_chat import batch
from test_zonal_projection import REQUEST


def test_K11_04_K07_03_K01_04_compare_both_paths_after_reopening(tmp_path):
    path = tmp_path / "两份地块统计.smartapp"
    app = Service(Project(path))
    first, second = app.db.create(), app.db.create()
    inputs = batch()
    originals = [f.content for f in inputs]
    direct = run(app, first, REQUEST + "，地块的源坐标系为 EPSG:4547", inputs)["current"]
    pending = run(app, second, AMBIGUOUS, inputs)
    assert pending["pending"] and not pending["current"]
    assert not pending["entries"][-1].get("version")
    reopened = Service(Project(path))
    result = run(reopened, second, "宗地坐标系是 ＥＰＳＧ：４５４７")["current"]
    assert direct["version"] == result["version"] == 1
    for key in ("query", "zonal", "stats", "preview", "extent"):
        assert direct[key] == result[key]
    assert direct["origins"]["source"]["turn"] == 1
    assert result["origins"]["source"]["turn"] == 2
    assert result["origins"]["source"]["quote"] == "ＥＰＳＧ：４５４７"
    assert [f.content for f in inputs] == originals
    for doc in (first, second):
        assert len(reopened.db.lineage(doc, 1)) == 1
    downloads = []
    for doc in (first, second):
        with ZipFile(BytesIO(reopened.db.raster(doc, 1, archive=True))) as bundle:
            downloads.append({name: bundle.read(name) for name in bundle.namelist()})
    assert "difference.tif" in downloads[0] and downloads[0] == downloads[1]
