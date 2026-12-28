import base64
import io
import json
from zipfile import ZipFile

import numpy as np
import pytest
import tifffile as tif
from fastapi.testclient import TestClient
from sa_agent.intent import parse
from sa_server.api import create_app
from sa_spec.models import File, Issue
from sa_tools.registry import execute
from test_cli import invoke
from test_ndvi import scene
from test_service import ready

Q = {"threshold": 5, "band": 1}


def single(values, west=500000, name="前期.tif"):
    raw = io.BytesIO()
    tif.imwrite(
        raw,
        np.asarray(values),
        metadata=None,
        photometric="minisblack",
        compression="deflate",
        extratags=[
            (33550, "d", 3, (10.0, 10.0, 0.0), False),
            (33922, "d", 6, (0.0, 0.0, 0.0, float(west), 3321000.0, 0.0), False),
            (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
            (42113, "s", 0, "255", False),
        ],
    )
    return File(name=name, content=base64.b64encode(raw.getvalue()).decode())


def demo():
    y, x = np.indices((280, 384))
    a = ((x * 3 + y * 5) % 23 + 90).astype("uint8")
    b = a.copy()
    b[(x - 260) ** 2 + (y - 84) ** 2 < 2600] += 25
    b[88:220, 53:175] -= 16
    b[(x - 235 - 15 * np.sin(y / 20) > 0) & (x - 235 - 15 * np.sin(y / 20) < 14)] += 8
    a[230:, :45] = 255
    b[:12, 120:] = 255
    return [single(a), single(b, name="后期.tif")]


def pair():
    return [
        single([[10, 10, 10, 255], [10, 255, 10, 10]]),
        single([[15, 5, 14, 255], [10, 70, 255, 10]], name="后期.tif"),
    ]


def test_K18_03_change_boundary_grid_and_exports():
    files = pair()
    raw = [f.content for f in files]
    reply = execute("rs.change", Q, files)
    assert reply.outcome == "changed" and [f.content for f in files] == raw
    stats = reply.result["stats"]
    assert stats["area"] == 200 and stats["stable"] == 3 and stats["invalid"] == 3
    assert stats["beforeInvalid"] == stats["afterInvalid"] == stats["bothInvalid"] == 1
    with ZipFile(io.BytesIO(base64.b64decode(reply.result["archive"]))) as z:
        assert set(z.namelist()) == {"change.tif", "difference.tif", "pixels.csv", "validity.csv"}
        np.testing.assert_equal(
            tif.imread(io.BytesIO(z.read("change.tif"))), [[1, 2, 0, 255], [0, 255, 255, 0]]
        )
        np.testing.assert_equal(
            tif.imread(io.BytesIO(z.read("difference.tif"))),
            [[5, -5, 4, np.nan], [0, np.nan, np.nan, 0]],
        )
        assert b"increase,1,100" in z.read("pixels.csv")
        assert b"bothInvalid,1,100" in z.read("validity.csv")
    assert execute("rs.change", Q, files).result == reply.result


def test_K18_03_mismatches_and_mask():
    a = single([[0]])
    assert execute("rs.change", Q, [a]).error == "pair"
    assert execute("rs.change", Q, [a, single([[1]], west=500001)]).error == "pair_grid"
    assert execute("rs.change", Q, [a, single([[255]])]).error == "pair_empty"
    assert execute("rs.change", Q | {"band": 2}, [a, a]).error == "band_range"
    assert execute("rs.change", Q, [scene(), scene(unit=("m", "m"))]).error == "pair_calibration"
    one = scene(calibration=((2, 5), (1, 0)))
    two = scene(nir=[[1, 2], [4, 12]], calibration=((2, 5), (1, 0)), mask=[[True, False], [True, True]])
    st = execute("rs.change", Q, [one, two]).result["stats"]
    assert st["increase"] == 1 and st["decrease"] == 0 and st["valid"] == 3


@pytest.mark.parametrize("value", [0, -1, 1e-8, 1e12, float("nan"), True, "10"])
def test_K03_02_change_parameters(value):
    assert execute("rs.change", Q | {"threshold": value}, pair()).error == "params"


@pytest.mark.parametrize("extra", ["，按地块统计", "，只看变化增加", "米", " 或 20", "，然后删除原件"])
def test_K07_03_strict_threshold(extra):
    with pytest.raises(Issue):
        parse("比较两期影像，第1波段，阈值是5" + extra, None, True)


def test_K03_04_threshold_update_undo_and_export(tmp_path):
    api = create_app(tmp_path, "http://testserver", "local-test")
    svc = api.state.service
    key = svc.db.create()
    svc.submit(key, "比较两期影像，第1波段，阈值5", pair())
    state = ready(svc, key)
    assert state["current"]["count"] == 2 and "archive" not in state["current"]
    svc.submit(key, "阈值改成4", [])
    state = ready(svc, key)
    assert state["current"]["count"] == 3 and state["before"]["count"] == 2
    svc.submit(key, "撤销", [])
    assert ready(svc, key)["current"]["count"] == 2
    with TestClient(api) as client:
        url = f"/api/chats/{key}/version/1/raster"
        auth = {"authorization": "Bearer local-test"}
        assert client.get(url + "?archive=true").status_code == 403
        assert client.get(url, headers=auth).status_code == 404
        r = client.get(url + "?archive=true", headers=auth)
        assert r.headers["content-type"] == "application/zip"
        assert ZipFile(io.BytesIO(r.content)).testzip() is None


def test_K03_06_change_cli(tmp_path):
    args = ["rs.change", "--params", json.dumps(Q)]
    for file in demo():
        path = tmp_path / file.name
        path.write_bytes(base64.b64decode(file.content))
        args.extend(["--input", str(path)])
    code, result = invoke(*args)
    assert code == 0 and result["results"][0]["result"]["stats"]["windows"] == 4
