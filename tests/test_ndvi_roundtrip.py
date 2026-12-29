"""Repeat the RS-F16 cancellation case through portable projects and downloads."""

import hashlib
import io
from fractions import Fraction

import numpy as np
import pytest
import tifffile
from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_lineage import run
from test_ndvi import scene
from test_ndvi_archive import check_archive

LOCATIONS = [(0, 1, 2), (0, 1, 256), (0, 256, 257), (0, 256, 512)]
PROMPT = "计算单景 NDVI，红光第 1 波段，近红外第 2 波段。"


def extreme_scene(positions, reverse):
    red = np.full((1, max(positions) + 1), -99.0)
    nir = red.copy()
    near = -1 + 2**-49
    red[0, list(positions)] = [near, 31, 1]
    nir[0, list(positions)] = [1, 33, near]
    # scene() writes NIR first. Supply unlabeled layers in the requested input order.
    first, second = (nir, red) if reverse else (red, nir)
    return scene(nir=first, red=second, labels=("", ""))


def verify_bundle(client, key, state, positions, reverse):
    result = state["current"]
    sign = -1 if reverse else 1
    expected = float(Fraction(sign, 96))
    assert result["stats"]["mean"] == expected and result["stats"]["outside"] == 2
    assert result["stats"]["valid"] == 3 and result["stats"]["total"] == max(positions) + 1
    digest = state["entries"][-1]["ndviBundle"]["sha256"]
    prefix = f"/api/chats/{key}/version/1/"
    raw = client.get(prefix + "raster").raise_for_status().content
    output = client.get(prefix + "ndvi?sha256=" + digest).raise_for_status().content
    assert hashlib.sha256(output).hexdigest() == digest
    row = check_archive(output, raw, result)
    assert float(row["mean"]) == expected and int(row["outside_range"]) == 2
    assert (row["red_band"], row["nir_band"]) == ("1", "2")
    values = tifffile.imread(io.BytesIO(raw))[0]
    assert np.flatnonzero(np.isfinite(values)).tolist() == list(positions)
    assert values[list(positions)].tolist() == [sign * (2**50 - 1), sign / 32, -sign * (2**50 - 1)]
    return output


@pytest.mark.parametrize("positions", LOCATIONS)
@pytest.mark.parametrize("reverse", [False, True])
def test_K18_03_RS_F16_cross_window_mean_persists_and_is_exported(tmp_path, positions, reverse):
    app = create_app(tmp_path, "http://testserver", "unit")
    service = app.state.service
    key = service.db.create()
    state = run(service, key, PROMPT, [extreme_scene(positions, reverse)])
    assert state["current"] and state["current"]["version"] == 1
    packed = run(service, key, "打包植被指数")
    headers = {"Authorization": "Bearer unit"}
    with TestClient(app, headers=headers) as c:
        original = verify_bundle(c, key, packed, positions, reverse)
    again = create_app(tmp_path, "http://testserver", "unit")
    copy = again.state.service
    assert copy.state(key)["current"] == state["current"]
    assert run(copy, key, "撤销")["current"] is None
    assert run(copy, key, "重做")["current"] == state["current"]
    replay = run(copy, key, "下载第1版的植被指数统计包")
    with TestClient(again, headers=headers) as c:
        assert verify_bundle(c, key, replay, positions, reverse) == original
