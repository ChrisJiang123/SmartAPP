"""The coverage fraction uses one whole parcel, not the buffer union or rounded CSV."""

import json

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import describe, execute
from test_archive_area_loss import boundary, saved, strip
from test_cli import invoke
from test_lineage import run
from test_parcel_lookup import mapped, parcel
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "start,width,height,percent",
    [
        (5, 1, 1, 100),
        (9, 1, 1, 100),
        (10, 1, 1, 0),
        (11, 1, 1, 0),
        (9.5, 1, 1, 50),
        (9.75, 1, 1, 25),
        (8.5, 2, 8, 75),
        (10 - 1 / 262144, 1, 256, 100 / 262144),
        (9 + 1 / 262144, 1, 256, 100 - 100 / 262144),
        (10 - 1 / 65536, 1, 1, 100 / 65536),
        (9 + 1 / 65536, 1, 1, 100 - 100 / 65536),
    ],
)
def test_K03_01_K03_06_K07_06_K18_03_read_one_buffer_fraction(tmp_path, start, width, height, percent):
    path = tmp_path / "占比.smartapp"
    app, key, original = saved(path, boundary(strip(start, width, height), strip(9.25, 1, 50, 3300500)))
    args = {"parcel_id": "0", "measurement": "coverage_percent"}
    response = parcel(app, key, **args)
    assert not response.error and response.outcome == "unchanged"
    assert response.result["coveragePercent"] == percent
    assert response.result["row"] == parcel(app, key, parcel_id="0").result["row"]
    assert response.result["row"]["area"] == width * height
    assert response.result["row"]["covered"] == percent / 100 * width * height
    assert "coveragePercent" not in parcel(app, key, parcel_id="0").result
    assert (
        parcel(app, key, parcel_id="1", measurement="coverage_percent").result["coveragePercent"] == 75
    )
    assert "coverage_percent" in json.dumps(describe("project.parcels"))
    code, out = invoke(
        "project.parcels", "--project", str(path), "--chat", key, "--params", json.dumps(args)
    )
    assert code == 0 and out["results"][0]["result"] == response.result
    assert app.db.read(key)["current"] == original and len(app.db.read(key)["entries"]) == 1


def test_K03_02_K18_03_only_use_the_buffer_area_ledger(tmp_path):
    args = {"parcel_id": "0", "measurement": "coverage_percent"}
    for other in [{"area_unit": "亩"}, {"site_label": "水源"}, {"change_only": True}]:
        assert execute("project.parcels", args | other, []).error == "params"
    app, key, _ = mapped(tmp_path / "周边查询.smartapp")
    assert parcel(app, key, **args).error == "parcel_coverage"
    app, key, _ = zone_map(tmp_path / "影像.smartapp")
    assert parcel(app, key, **args).error == "parcel_measure"
    app, key, first = saved(tmp_path / "不同版本.smartapp", boundary(strip(9.5, 1, 1)))
    in_mu = run(app, key, "把面积单位改为亩")["current"]
    assert in_mu["displayUnit"] == "亩"
    assert parcel(app, key, **args).result["coveragePercent"] == 50
    assert run(app, key, "改成20米")["current"]["version"] == 3
    assert parcel(app, key, **args).result["coveragePercent"] == 100
    assert parcel(app, key, **args, version=first["version"]).result["coveragePercent"] == 50


@pytest.mark.parametrize(
    "total,covered,remaining",
    [(0, 0, 0), (1, 2, 0), (1, 0.5, 0.25), (1, 1, 1 / 2**24), (1e307, 1e-24, 1e307)],
)
def test_K03_02_K18_03_no_percentage_for_contradictory_or_lost_values(
    tmp_path, monkeypatch, total, covered, remaining
):
    app, key, record = saved(tmp_path / "冲突.smartapp", boundary(strip(9.5, 1, 1)))
    record["rows"][0].update(area=total, covered=covered, remaining=remaining)
    monkeypatch.setattr(ProjectRef, "checked_version", lambda *args: (1, record, []))
    reply = parcel(app, key, parcel_id="0", measurement="coverage_percent")
    assert reply.error == "balance" and not reply.result
