import base64
import hashlib
import io
import json

import pytest
import shapefile
from pyproj import CRS
from sa_agent.work import Service
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q, demo, pair
from test_cli import invoke
from test_service import ready
from test_zonal import PARAMS, parcels


def shp(cpg=True, split=20):
    shp, dbf, shx = io.BytesIO(), io.BytesIO(), io.BytesIO()
    with shapefile.Writer(shp=shp, dbf=dbf, shx=shx, encoding="utf-8") as w:
        w.field("id", "C")
        for key, x, end in [("地块", 0, split), ("东区", split, 3840)]:
            w.poly(
                [
                    [
                        [500000 + x, 3321000],
                        [500000 + end, 3321000],
                        [500000 + end, 3318200],
                        [500000 + x, 3318200],
                        [500000 + x, 3321000],
                    ]
                ]
            )
            w.record(key)
    parts = {
        "SHP": shp.getvalue(),
        "dbf": dbf.getvalue(),
        "shx": shx.getvalue(),
        "prj": CRS.from_epsg(4547).to_wkt().encode(),
    }
    if cpg:
        parts["cpg"] = b"65001"
    return [
        File(name=f"界线.{ext}", content=base64.b64encode(raw).decode()) for ext, raw in parts.items()
    ]


def sample():
    before, after = demo()
    return [before, *shp(False, split=1750), after]


def test_K07_03_absent_source_only_allowed_with_prj():
    assert execute("rs.zonal", Q, [*pair(), parcels([(0, -20, 40, 0)])]).error == "zonal_source"
    inputs = shp()
    inputs[0].name = "另一套.shp"
    assert execute("rs.zonal", Q, [*pair(), *inputs]).error == "parts"


def test_K01_02_K07_03_prj_source_and_cli(tmp_path):
    before, after = pair()
    files = [before, *reversed(shp()), after]
    raw = [f.model_dump() for f in files]
    report = execute("rs.zonal", Q, files)
    assert report.error is None
    assert any("PRJ" in text and "4547" in text for text in report.notices)
    assert any("UTF-8" in text for text in report.notices)
    assert report.result["sourceCrs"] == 4547
    b, a = report.result["zonal"]["rows"]
    assert a["id"] == "地块" and a["increase"] == a["decrease"] == 1
    assert b["id"] == "东区" and b["changed"] == 0
    assert [f.model_dump() for f in files] == raw
    args = ["rs.zonal", "--params", json.dumps(Q)]
    for file in files:
        path = tmp_path / file.name
        path.write_bytes(base64.b64decode(file.content))
        args.extend(["--input", str(path)])
    code, result = invoke(*args)
    assert code == 0 and result["results"][0]["result"]["zonal"]["rows"] == [b, a]


@pytest.mark.parametrize("error", ["source_conflict", "parts", "encoding", "zonal_input", "files"])
def test_K01_03_shp_invalid_groups(error):
    inputs = shp()
    params = PARAMS
    if error == "source_conflict":
        params = Q | {"source": 4490}
    if error == "parts":
        inputs.pop(3)
    if error == "encoding":
        inputs = shp(False)
    if error == "zonal_input":
        inputs.append(parcels([(0, -20, 40, 0)]))
    if error == "files":
        inputs.extend([parcels([(0, -20, 40, 0)])] * 2)
    reply = execute("rs.zonal", params, [*pair(), *inputs])
    assert reply.error == error and not reply.result


def test_K07_03_shp_encoding_recovery_and_lineage(tmp_path):
    path = tmp_path / "分区.smartapp"
    svc = Service(Project(path))
    key = svc.db.create()
    inputs = [*pair(), *shp(False)]
    svc.submit(key, "比较两期影像，第1波段，阈值5，按地块统计变化面积", inputs)
    state = ready(svc, key)
    assert state["pending"] and state["current"] is None
    entry = state["entries"][-1]
    assert entry["choiceKind"] == "codec"
    svc = Service(Project(path))
    svc.submit(key, "不清楚", [])
    assert ready(svc, key)["entries"][-1]["options"] == entry["options"]
    svc.submit(key, next(x for x in entry["options"] if "地块" in x), [])
    assert ready(svc, key)["current"]["zonal"]["changed"] == 2
    svc.submit(key, "阈值改为4", [])
    assert ready(svc, key)["current"]["zonal"]["changed"] == 3
    item = svc.db.lineage(key, 2)[-1]
    assert item["command"] == "rs.zonal" and item["sourceCrs"] == 4547
    original = {f.name: hashlib.sha256(base64.b64decode(f.content)).hexdigest() for f in inputs}
    assert {s["name"]: s["sha256"] for s in item["sources"]} == original
    assert next(s["codec"] for s in item["sources"] if s["name"] == "界线.SHP") == "utf-8"
