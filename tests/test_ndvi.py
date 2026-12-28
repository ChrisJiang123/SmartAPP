import base64
import io
import json
from xml.etree import ElementTree as ET

import numpy as np
import pytest
import tifffile as tif
from fastapi.testclient import TestClient
from sa_agent.work import Service
from sa_server.api import create_app
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_service import ready


def scene(
    *,
    red=None,
    nir=None,
    labels=("NIR", "Red"),
    calibration=None,
    geo=True,
    code=4547,
    unit=None,
    mask=None,
    planar="contig",
):
    r = np.array(red if red is not None else [[1, 2], [3, 4]], dtype="float64")
    n = np.array(nir if nir is not None else [[3, 2], [1, 12]], dtype="float64")
    meta = ET.Element("GDALMetadata")
    for i, name in enumerate(labels):
        if name:
            ET.SubElement(
                meta, "Item", name="DESCRIPTION", role="description", sample=str(i)
            ).text = name
        if calibration:
            for role, v in zip(("scale", "offset"), calibration[i], strict=True):
                ET.SubElement(meta, "Item", name=role.upper(), role=role, sample=str(i)).text = str(v)
        if unit:
            ET.SubElement(meta, "Item", name="UNITTYPE", role="unittype", sample=str(i)).text = unit[i]
    extra = [
        (42112, "s", 0, ET.tostring(meta, encoding="ascii", xml_declaration=False), False),
        (42113, "s", 0, "-99", False),
    ]
    if geo:
        extra += [
            (33550, "d", 3, (10.0, 10.0, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, 500000.0, 3321000.0, 0.0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, code), False),
        ]
    raw = io.BytesIO()
    with tif.TiffWriter(raw) as writer:
        writer.write(
            np.stack([n, r], axis=0 if planar == "separate" else -1),
            planarconfig=planar,
            photometric="minisblack",
            metadata=None,
            extratags=extra,
            compression="deflate",
        )
        if mask is not None:
            writer.write(np.array(mask, dtype=bool), subfiletype=4, photometric="mask", metadata=None)
    return File(name="测区.tif", content=base64.b64encode(raw.getvalue()).decode())


def desktop_scene():
    y, x = np.indices((112, 160))
    r = np.full(x.shape, 0.28)
    n = 0.3 + 0.15 * np.sin(x / 15) + 0.08 * np.cos(y / 11) + ((x // 20 + y // 16) % 2) * 0.2
    n[np.abs(x - 70 - 15 * np.sin(y / 20)) < 5] = 0.05
    return scene(red=r, nir=n, calibration=((1, 0), (1, 0)), unit=("reflectance", "reflectance"))


def pixels(result):
    with tif.TiffFile(io.BytesIO(base64.b64decode(result["geotiff"]))) as f:
        page = f.pages[0]
        assert page.tags[33550].value[:2] == (10.0, 10.0)
        assert page.tags[33922].value[3:5] == (500000.0, 3321000.0)
        assert page.tags[34735].value[-1] == 4547
        assert np.isnan(page.nodata) and page.dtype == np.float64
        return page.asarray()


@pytest.mark.parametrize("storage", ["contig", "separate"])
def test_RS_D04_ndvi_float64_and_reference(storage):
    f = scene(planar=storage)
    source = f.content
    r = execute("rs.ndvi", {}, [f])
    assert not r.error and r.outcome == "changed" and f.content == source
    out = r.result
    assert out["analysis"] == "ndvi" and out["query"]["nir_band"] == 1 and out["query"]["red_band"] == 2
    assert out["extent"] == [500000, 3320980, 500020, 3321000] and out["crs"] == 4547
    assert out["stats"]["valid"] == 4 and out["stats"]["mean"] == pytest.approx(0.125)
    assert out["preview"].startswith("data:image/png;base64,")
    assert r.notices and r.losses
    np.testing.assert_array_equal(pixels(out), [[0.5, 0], [-0.5, 0.5]])


def test_RS_D04_empty_first_tile_and_partial_edges():
    r = np.ones((257, 515), dtype=float)
    n = np.full(r.shape, 3.0)
    n[:256, :256] = -99.0
    n[-1, -1] = 5.0
    report = execute("rs.ndvi", {}, [scene(red=r, nir=n)]).result
    st = report["stats"]
    assert st["windows"] == 6 and st["nirInvalid"] == 256 * 256
    assert st["valid"] == r.size - 256 * 256
    assert (
        sum(st[k] for k in ("valid", "redInvalid", "nirInvalid", "bothInvalid", "zero", "unstable"))
        == r.size
    )
    assert st["mean"] == pytest.approx(((st["valid"] - 1) * 0.5 + 2 / 3) / st["valid"])
    assert pixels(report)[-1, -1] == pytest.approx(2 / 3)


def test_RS_D04_scale_offset_independent_and_no_clamp():
    f = scene(calibration=((2, 1), (1, -2)))
    out = execute("rs.ndvi", {}, [f]).result
    np.testing.assert_allclose(pixels(out), [[8 / 6, 1], [2 / 4, 23 / 27]])
    assert out["stats"]["outside"] == 1


def test_RS_D04_mask_zero_near_zero_nonfinite():
    r = [[1, 1, -99, 1], [0, 1, 1, 1]]
    n = [[3, 5, 4, np.nan], [0, np.nextafter(-1.0, 0.0), -3, -99]]
    f = scene(red=r, nir=n, mask=[[1, 0, 1, 1], [1, 1, 1, 1]])
    out = execute("rs.ndvi", {}, [f]).result
    st = out["stats"]
    assert [st[k] for k in ("valid", "redInvalid", "nirInvalid", "bothInvalid", "zero", "unstable")] == [
        2,
        1,
        2,
        1,
        1,
        1,
    ]
    np.testing.assert_allclose(
        pixels(out), [[0.5, np.nan, np.nan, np.nan], [np.nan, np.nan, 2, np.nan]], equal_nan=True
    )


@pytest.mark.parametrize(
    ("kwargs", "error"),
    [
        ({"geo": False}, "grid"),
        ({"code": 4526}, "grid"),
        ({"code": 4326}, "grid"),
        ({"calibration": ((0, 0), (1, 0))}, "calibration"),
        ({"unit": ("DN", "reflectance")}, "calibration"),
        ({"red": [[0]], "nir": [[0]]}, "ndvi_empty"),
    ],
)
def test_RS_D04_unsupported_ndvi(kwargs, error):
    r = execute("rs.ndvi", {}, [scene(**kwargs)])
    assert r.error == error and not r.result and r.outcome == "projectUnchanged"


def test_RS_D04_ask_resume_rename_export_and_undo(tmp_path):
    api = create_app(tmp_path, "http://testserver", "local-test")
    svc = api.state.service
    k = svc.db.create()
    svc.submit(k, "计算 NDVI", [scene(labels=("", ""))])
    first = ready(svc, k)
    assert first["current"] is None and first["pending"] and first["entries"][-1]["needNdvi"]
    svc = Service(Project(tmp_path / "SmartApp.smartapp"))
    svc.submit(k, "红光第2层，近红外第1层", [])
    result = ready(svc, k)["current"]
    assert (
        result["analysis"] == "ndvi" and result["version"] == 1 and "geotiff" not in json.dumps(result)
    )
    svc.submit(k, "把标题改成植被指数", [])
    assert ready(svc, k)["current"]["version"] == 2
    assert svc.db.lineage(k, 2)[0]["command"] == "rs.ndvi"
    with TestClient(api) as client:
        url = f"/api/chats/{k}/version/2/raster"
        assert client.get(url).status_code == 403
        r = client.get(url, headers={"authorization": "Bearer local-test"})
        assert r.status_code == 200 and r.headers["content-type"] == "image/tiff"
        np.testing.assert_array_equal(tif.imread(io.BytesIO(r.content)), [[0.5, 0], [-0.5, 0.5]])
        wrong_key = svc.db.create()
        auth = {"authorization": "Bearer local-test"}
        assert client.get(f"/api/chats/{wrong_key}/version/2/raster", headers=auth).status_code == 404
    svc.submit(k, "撤销", [])
    assert ready(svc, k)["current"] == result
    import sqlite3

    with sqlite3.connect(svc.db.path) as db:
        db.execute("UPDATE rasters SET content=?", (b"bad",))
    with TestClient(api) as client:
        assert client.get(url, headers=auth).status_code == 409
