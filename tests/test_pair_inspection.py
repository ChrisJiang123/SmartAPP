"""Read only the selected pair of headers. Point to missing metadata without assuming a threshold."""

import base64
import hashlib
import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_change import Q, pair
from test_cli import invoke
from test_lineage import run
from test_ndvi import scene
from test_pair_grid import misaligned


def test_K18_03_K01_03_pair_headers_not_pixels(monkeypatch):
    def denied(*a, **kw):
        pytest.fail("pixel read")

    monkeypatch.setattr("sa_data.change.read_band", denied)
    monkeypatch.setattr("sa_data.bands.samples", denied)
    f = pair()
    hashes = [hashlib.sha256(base64.b64decode(file.content)).hexdigest() for file in f]
    report = execute("rs.check_pair", {"band": 1}, f)
    assert report.outcome == "unchanged" and not report.error
    assert describe("rs.check_pair")["inputs"] == ["before", "after"]
    r = report.result
    assert (
        [v["sha256"] for v in r["inputs"]] == hashes
        and r["scale"] == 1
        and r["offset"] == 0
        and r["unit"] is None
    )
    assert r["crs"] == 4547 and r["width"] == 4 and r["height"] == 2
    assert (
        r["cellSize"] == [10, 10]
        and r["pixelArea"] == 100
        and r["bounds"] == [500000, 3320980, 500040, 3321000]
    )
    assert (
        "archive" not in r and "stats" not in r and "threshold" not in r and "未读取像元" in r["summary"]
    )
    assert [hashlib.sha256(base64.b64decode(file.content)).hexdigest() for file in f] == hashes


@pytest.mark.parametrize(
    "params",
    [{}, {"band": 0}, {"band": True}, {"band": 1.1}, {"band": "1"}, {"band": 1, "threshold": 5}],
)
def test_K03_02_pair_preflight_inputs(params):
    assert execute("rs.check_pair", params, pair()).error == "params"


def test_K18_03_K01_03_shared_read_checks():
    for f in (misaligned(), [scene(), scene(unit=("m", "m"))], [scene(), scene(geo=False)]):
        pre = execute("rs.check_pair", {"band": 1}, f)
        real = execute("rs.change", Q, f)
        assert pre.error == real.error and pre.error and pre.notices == real.notices
    assert execute("rs.check_pair", {"band": 2}, pair()).error == "band_range"
    a = scene(labels=("Private A", "B04"))
    b = scene(labels=("Private B", "B04"))
    info = execute("rs.check_pair", {"band": 1}, [a, b])
    assert "描述不一致" in str(info.notices) and "Private" not in str(info)
    assert not execute("rs.check_pair", {"band": 2}, [a, a]).error


@pytest.mark.parametrize(
    "phrase",
    [
        "核对两期影像，第1层",
        "检查一下前后两期栅格，波段1",
        "双时相影像第 1 波段能直接比较吗？",
        "预检两期影像第１波段",
    ],
)
def test_K01_03_K18_04_continue_after_read_only_preflight(tmp_path, phrase):
    path = tmp_path / "核对.smartapp"
    svc = Service(Project(path))
    k = svc.db.create()
    state = run(svc, k, phrase, pair())
    assert not state["current"] and "EPSG:4547" in state["entries"][-1]["answer"] and state["pending"]
    assert "前期.tif" in str(state["entries"][-1]["notices"])
    svc = Service(Project(path))
    saved = run(svc, k, "比较两期影像，第1波段，阈值5")["current"]
    assert saved["version"] == 1 and saved["count"] == 2
    assert run(svc, k, phrase)["current"] == saved
    assert run(svc, k, "阈值改为4")["current"]["version"] == 2


def test_K03_06_pair_preflight_cli(tmp_path):
    inputs = []
    for f in pair():
        dest = tmp_path / f.name
        dest.write_bytes(base64.b64decode(f.content))
        inputs.extend(["--input", str(dest)])
    status, doc = invoke("rs.check_pair", "--params", json.dumps({"band": 1}), *inputs)
    assert status == 0 and doc["results"][0]["result"]["width"] == 4


def test_K07_03_after_preflight_limit_only_retries_and_preserves_sources(tmp_path):
    path = tmp_path / "追问.smartapp"
    svc = Service(Project(path))
    k = svc.db.create()
    run(svc, k, "核对两期影像第 1 波段", pair())
    run(svc, k, "核对本次对话")
    assert run(svc, k, "阈值是0")["current"] is None
    svc = Service(Project(path))
    done = run(svc, k, "阈值取 5")["current"]
    assert done["count"] == 2
    assert done["origins"]["band"] == {"value": 1, "turn": 1, "source": "user", "quote": "第 1 波段"}
    assert done["origins"]["threshold"]["turn"] == 4
    assert run(svc, k, "阈值改成4")["current"]["count"] == 3
    assert run(svc, k, "撤销")["current"] == done


def test_K07_03_preflight_cannot_bind_a_different_pair(tmp_path):
    svc = Service(Project(tmp_path / "替换.smartapp"))
    k = svc.db.create()
    run(svc, k, "预检两期影像第1层", pair())
    assert run(svc, k, "阈值5", misaligned())["current"] is None


def test_K07_03_current_results_can_preflight_a_different_band(tmp_path):
    svc = Service(Project(tmp_path / "重新选层.smartapp"))
    k = svc.db.create()
    files = [scene(), scene(nir=[[18, 22], [14, 12]])]
    v1 = run(svc, k, "比较两期影像第1层，阈值5", files)["current"]
    assert v1["count"] == 3
    assert run(svc, k, "核对两期影像第2层")["current"] == v1
    v2 = run(svc, k, "阈值5")["current"]
    assert v2["query"]["band"] == 2 and v2["count"] == 0
    assert v2["origins"]["band"]["turn"] == 2 and v2["origins"]["threshold"]["turn"] == 3


def test_K18_03_header_preflight_rejects_nonreal_samples(monkeypatch):
    import numpy as np
    from test_change import single

    def denied(*args):
        pytest.fail("must reject an unsupported band before the pixel loop")

    monkeypatch.setattr("sa_data.change.read_band", denied)
    f = [single(np.array([[1 + 2j]], dtype="complex64")), single([[1]])]
    assert execute("rs.check_pair", {"band": 1}, f).error == "pair"
    assert execute("rs.change", Q, f).error == "pair"
