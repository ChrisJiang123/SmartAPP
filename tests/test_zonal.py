import base64
import io
import json
from zipfile import ZipFile

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q, demo, pair
from test_gis import layer
from test_service import ready

PARAMS = Q | {"source": 4547}


def parcels(boxes):
    rings = []
    for west, south, east, north in boxes:
        rings.append(
            [
                [
                    [500000 + x, 3321000 + y]
                    for x, y in [
                        (west, south),
                        (east, south),
                        (east, north),
                        (west, north),
                        (west, south),
                    ]
                ]
            ]
        )
    file = layer("地块", "Polygon", rings)
    obj = json.loads(file.content)
    obj["features"].reverse()
    file.content = json.dumps(obj)
    return file


def example():
    return [*demo(), parcels([(0, -2800, 1400, 0), (1400, -2800, 3200, 0), (3200, -2800, 3840, 0)])]


def test_K18_03_shared_centres_and_reversed_order():
    regions = parcels([(0, -20, 15, 0), (15, -20, 40, 0), (50, -10, 60, 0)])
    result = execute("rs.zonal", PARAMS, [regions, *pair()]).result
    zones = result["zonal"]
    a, b, c = zones["rows"]
    assert a["id"] == "0" and a["shared"] == 2 and a["changed"] == 2
    assert a["increase"] == a["decrease"] == a["beforeInvalid"] == 1
    assert b["afterInvalid"] == b["bothInvalid"] == 1 and b["changed"] == 0
    assert c["status"] == "outside_grid" and a["area"] == 200
    assert zones["outside"]["pixels"] == 0 and zones["shared"] == 2
    with ZipFile(io.BytesIO(base64.b64decode(result["archive"]))) as z:
        assert len(z.read("zonal.csv").decode("utf-8-sig").splitlines()) == 4


def test_K18_03_overlay_clips_to_grid_preserving_rows_and_holes():
    regions = parcels([(-10, -30, 15, 10), (40, -20, 55, 0), (55, -20, 60, 0)])
    obj = json.loads(regions.content)
    geometry = obj["features"][-1]["geometry"]
    hole = [[500001, 3320999], [500001, 3320998], [500002, 3320998], [500001, 3320999]]
    geometry["coordinates"].append(hole)
    geometry["type"] = "MultiPolygon"
    geometry["coordinates"] = [
        geometry["coordinates"],
        [[[500020, 3321000], [500025, 3321000], [500025, 3321005], [500020, 3321000]]],
    ]
    regions.content = json.dumps(obj)
    out = execute("rs.zonal", PARAMS, [*pair(), regions]).result["zonal"]
    assert [row["status"] for row in out["rows"]] == ["observed", "outside_grid", "outside_grid"]
    assert out["rows"][0]["gridArea"] == 299.5
    assert out["rows"][0]["parcelArea"] > 299.5
    (overlay,) = out["parcels"]
    assert overlay["id"] == "0" and overlay["geometry"]["type"] == "Polygon"
    outer, inner = overlay["geometry"]["coordinates"]
    assert len(inner) == 4
    assert {tuple(pt) for pt in outer} == {
        (e, n) for e in (500000, 500015) for n in (3320980, 3321000)
    }


def test_K18_03_no_valid_and_no_centre():
    regions = parcels([(30, -10, 40, 0), (1, -2, 2, -1), (5, -18, 9, -12), (1, -19, 5, -11)])
    out = execute("rs.zonal", PARAMS, [*pair(), regions]).result["zonal"]
    assert [r["status"] for r in out["rows"]] == ["no_valid", "no_center", "observed", "shared_only"]
    assert out["unobserved"] == 3 and out["outside"]["pixels"] == 6


def test_K18_03_multiple_tiles_and_balanced_totals():
    result = execute("rs.zonal", PARAMS, example()).result
    zones = result["zonal"]
    assert zones["outside"]["pixels"] == 0
    for name in (
        "valid",
        "changed",
        "beforeInvalid",
        "afterInvalid",
        "bothInvalid",
        "stable",
        "increase",
        "decrease",
        "area",
    ):
        assert sum(item[name] for item in zones["rows"]) == result["stats"][name]


@pytest.mark.parametrize("source,error", [(4547, "overlap"), (4490, "source_conflict")])
def test_K02_02_prevent_double_count(source, error):
    regions = parcels([(0, -20, 18, 0), (15, -20, 40, 0)])
    assert execute("rs.zonal", PARAMS | {"source": source}, [*pair(), regions]).error == error


def test_K07_03_ask_resume_and_edit_zonal(tmp_path):
    path = tmp_path / "分区.smartapp"
    svc = Service(Project(path))
    key = svc.db.create()
    svc.submit(
        key, "比较两期影像，第1波段，阈值5，按地块统计变化面积", [*pair(), parcels([(0, -20, 40, 0)])]
    )
    state = ready(svc, key)
    assert state["pending"] and state["current"] is None
    svc = Service(Project(path))
    svc.submit(key, "EPSG:999999", [])
    assert ready(svc, key)["pending"]
    svc.submit(key, "地块源 EPSG:4547", [])
    assert ready(svc, key)["current"]["zonal"]["changed"] == 2
    svc.submit(key, "阈值改为4", [])
    assert ready(svc, key)["current"]["zonal"]["changed"] == 3
    assert svc.db.lineage(key, 2)[-1]["command"] == "rs.zonal"
