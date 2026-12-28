import base64
import hashlib
import json

import shapely as sh
from sa_agent.work import Service
from sa_data.uncovered import layer
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q, pair
from test_cli import invoke
from test_lineage import run
from test_zonal import PARAMS, example, parcels


def packaged(file):
    features = json.loads(file.content)["features"]
    records = [(f["id"], sh.MultiPolygon([sh.geometry.shape(f["geometry"])])) for f in features]
    return File(name="分区.gpkg", content=layer(4547, records))


def sample():
    return packaged(example()[-1])


def test_K01_02_K18_03_gpkg_partition_and_cli(tmp_path):
    before, after = pair()
    vector = parcels([(0, -20, 15, 0), (15, -20, 40, 0), (50, -10, 60, 0)])
    doc = packaged(vector)
    selection = doc.model_copy(update={"gpkg_layer": "uncovered", "gpkg_id": "parcel_id"})
    expected = execute("rs.zonal", PARAMS, [before, vector, after]).result
    data = [before, selection, after]
    report = execute("rs.zonal", Q, data)
    assert report.error is None
    assert any("GeoPackage" in note and "4547" in note for note in report.notices)
    assert not any("PRJ" in note for note in report.notices)
    assert report.result["sourceCrs"] == 4547
    for key in ("rows", "shared", "changed"):
        assert report.result["zonal"][key] == expected["zonal"][key]
    assert execute("rs.zonal", Q | {"source": 4490}, data).error == "source_conflict"
    assert execute("rs.zonal", Q, [before, doc, after]).choice["kind"] == "gpkg_id"
    args = ["rs.zonal", "--params", json.dumps(Q), "--gpkg-layer", "uncovered", "--gpkg-id", "parcel_id"]
    for f in data:
        path = tmp_path / f.name
        path.write_bytes(base64.b64decode(f.content))
        args.extend(["--input", str(path)])
    code, result = invoke(*args)
    assert code == 0 and result["results"][0]["result"]["zonal"]["rows"] == expected["zonal"]["rows"]


def test_K07_03_gpkg_reference_after_restart_and_threshold_edit(tmp_path):
    path = tmp_path / "分区.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    doc = packaged(parcels([(0, -20, 40, 0)]))
    waiting = run(app, key, "比较两期影像，第1波段，阈值5，按地块统计变化面积", [*pair(), doc])
    assert waiting["entries"][-1]["choiceKind"] == "gpkg_id" and not waiting["current"]
    app = Service(Project(path))
    result = run(app, key, "parcel_id")["current"]
    assert result["zonal"]["changed"] == 2
    inferred = result["origins"]["source"]
    assert inferred["source"] == "inferred" and "GeoPackage" in inferred["reason"]
    assert "PRJ" not in inferred["reason"] and inferred["value"] == 4547
    revised = run(app, key, "阈值改为4")["current"]
    assert revised["zonal"]["changed"] == 3 and revised["origins"]["source"] == inferred
    assert revised["origins"]["band"]["turn"] == 1
    trace = app.db.lineage(key, 2)[-1]
    item = next(s for s in trace["sources"] if s["name"] == doc.name)
    assert item["sha256"] == hashlib.sha256(base64.b64decode(doc.content)).hexdigest()
    assert item["gpkg_layer"] == "uncovered" and item["gpkg_id"] == "parcel_id"
