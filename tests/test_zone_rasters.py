"""Archive B, grid_zones. Keep the 114° central meridian in both representations."""

import base64
import io
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from sa_agent.work import Service
from sa_spec.models import DetailedIssue, File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import layer
from test_lineage import run

BASE = {4547: 500000, 4526: 38500000}
INVALID = [
    (4547, 38500000),
    (4526, 500000),
    (4526, 37500000),
    (4526, 39500000),
    (4547, 3321000),
    (4526, 38999980),
    (4547, 999980),
]
CASES = ["rs.ndvi", "rs.change", "rs.zonal"]


def inputs(cmd, code, west):
    def scene(name, data):
        raw = io.BytesIO()
        tif.imwrite(
            raw,
            np.full((2, 4, len(data)), data, dtype="int16")
            if len(data) > 1
            else np.full((2, 4), data[0], dtype="int16"),
            photometric="minisblack",
            planarconfig="contig" if len(data) > 1 else None,
            metadata=None,
            extratags=[
                (33550, "d", 3, (10.0, 5.0, 0.0), False),
                (33922, "d", 6, (0.0, 0.0, 0.0, float(west), 3321000.0, 0.0), False),
                (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, code), False),
            ],
        )
        return File(name=name + ".tif", content=base64.b64encode(raw.getvalue()).decode())

    if cmd == "rs.ndvi":
        return {"red_band": 1, "nir_band": 2}, [scene("测区", [1, 3])]
    params = {"band": 1, "threshold": 5}
    files = [scene("前期", [80]), scene("后期", [120])]
    if cmd == "rs.zonal":
        params["source"] = code
        e = BASE[code]
        ring = [[e, 3320990], [e + 40, 3320990], [e + 40, 3321000], [e, 3321000], [e, 3320990]]
        files.append(layer("地块", "Polygon", [[ring]], code))
    return params, files


@pytest.mark.parametrize("cmd", CASES)
@pytest.mark.parametrize("code,west", INVALID)
def test_K18_03_K02_02_grid_prefix_before_and_after_calculation(cmd, code, west):
    p, files = inputs(cmd, code, west)
    original = [f.model_dump() for f in files]
    response = execute(cmd, p, files)
    assert response.error == "grid" and not response.result
    (notice,) = response.notices
    assert f"EPSG:{code}" in notice and "东坐标" in notice and "带号" in notice
    if cmd == "rs.ndvi":
        check = execute("data.check", {}, files)
        assert check.result["issues"] == ["grid"] and notice in check.notices
        for choice in [{}, p]:
            guide = execute("rs.bands", choice, files)
            assert guide.outcome == "unchanged" and notice in guide.notices
            assert len(guide.result["layers"]) == 2
            assert guide.result["issues"] == ["grid"]
    else:
        assert "前期" in notice
        pre = execute("rs.check_pair", {"band": 1}, files[:2])
        assert pre.error == "grid" and notice in pre.notices
        other = inputs(cmd, code, BASE[code])[1]
        other[1] = files[1]
        rejected = execute(cmd, p, other)
        assert rejected.error == "grid" and rejected.notices == [notice.replace("前期", "后期")]
    assert [f.model_dump() for f in files] == original


@pytest.mark.parametrize("cmd", CASES)
@pytest.mark.parametrize("code,west", list(BASE.items()))
def test_K18_03_K02_02_zone_retained_in_export(cmd, code, west):
    p, files = inputs(cmd, code, west)
    original = [f.model_dump() for f in files]
    r = execute(cmd, p, files).result
    assert r["crs"] == code and r["extent"] == [west, 3320990, west + 40, 3321000]
    assert r["stats"]["valid"] == 8
    if cmd == "rs.ndvi":
        assert r["pixelArea"] == 50
        data = base64.b64decode(r["geotiff"])
        assert not execute("rs.bands", {}, files).result.get("issues")
    else:
        assert r["stats"]["pixelArea"] == 50 and r["stats"]["area"] == 400
        assert r["stats"]["increase"] == 8
        if cmd == "rs.zonal":
            (only,) = r["zonal"]["rows"]
            assert only["increase"] == 8 and only["area"] == 400
        with ZipFile(io.BytesIO(base64.b64decode(r["archive"]))) as z:
            data = z.read("difference.tif")
    with tif.TiffFile(io.BytesIO(data)) as t:
        page = t.pages[0]
        assert page.tags[33550].value == (10, 5, 0)
        assert page.tags[33922].value == (0, 0, 0, west, 3321000, 0)
        assert page.tags[34735].value[-4:] == (3072, 0, 1, code)
        np.testing.assert_array_equal(page.asarray(), np.full((2, 4), 0.5 if cmd == "rs.ndvi" else 40))
    assert [f.model_dump() for f in files] == original
    assert execute(cmd, p, files).result == r


TEXTS = {
    "rs.ndvi": "算一下植被指数，红光第1层，近红外第2层",
    "rs.change": "比较两期影像，第1波段，阈值5",
    "rs.zonal": "比较两期影像，第1波段，阈值5，按地块统计变化面积，地块源EPSG:4547",
}


@pytest.mark.parametrize("cmd", CASES)
def test_K18_03_K01_05_prior_layer_survives_failed_recheck(cmd, tmp_path, monkeypatch):
    path = tmp_path / "影像复核.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    text = TEXTS[cmd]
    _, bad = inputs(cmd, 4547, 38500000)
    blocked = run(app, key, text, bad)
    assert not blocked["current"] and "带号" in blocked["entries"][-1]["problems"][0]
    _, good = inputs(cmd, 4547, 500000)
    record = run(app, key, text, good)["current"]
    assert record["version"] == 1
    blob = app.db.raster(key, 1, archive=cmd != "rs.ndvi")
    app = Service(Project(path))

    def reject(*args, **kwargs):
        raise DetailedIssue("grid", "投影复核停止")

    with monkeypatch.context() as patch:
        patch.setattr("sa_data.ndvi.check_extent", reject)
        again = run(app, key, text, good)
        assert "投影复核停止" in again["entries"][-1]["problems"][0]
        assert again["current"] == record == app.db.read(key, 1, review=True)["current"]
        assert app.db.raster(key, 1, archive=cmd != "rs.ndvi") == blob
    assert run(app, key, text, good)["current"]["version"] == 2
    assert app.db.raster(key, 2, archive=cmd != "rs.ndvi") == blob
