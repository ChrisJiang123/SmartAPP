"""Match archive examples by sample values, independently of filename and epoch order."""

import base64
import hashlib
import io
from zipfile import ZipFile

import numpy as np
import pytest
from sa_agent.work import Service
from sa_data import sample_raster
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_change import Q, pair, single
from test_lineage import run
from test_zonal import PARAMS, parcels


@pytest.fixture
def known(monkeypatch):
    raw = np.array([[10, 10, 10, np.nan], [10, np.nan, 10, 10]], dtype="<f8")
    second = np.array([[15, 5, 14, np.nan], [10, 70, np.nan, 10]], dtype="<f8")
    monkeypatch.setattr(
        sample_raster,
        "PAIR",
        {
            raw.shape: {
                hashlib.sha256(raw.tobytes()).hexdigest(): "before",
                hashlib.sha256(second.tobytes()).hexdigest(): "after",
            }
        },
    )
    return pair()


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize("zonal", [False, True])
def test_K18_03_K01_04_compare_in_submitted_order_and_disclose_original_epochs(known, reverse, zonal):
    files = known[::-1] if reverse else known
    for idx, f in enumerate(files):
        f.name = f"影像{idx}.tif"
    if zonal:
        files.append(parcels([(0, -20, 40, 0)]))
    result = execute("rs.zonal" if zonal else "rs.change", PARAMS if zonal else Q, files)
    assert not result.error
    expected = (
        {"before": "after", "after": "before"} if reverse else {"before": "before", "after": "after"}
    )
    assert result.result["sampleScenes"] == expected and result.result["demo"]
    with ZipFile(io.BytesIO(base64.b64decode(result.result["archive"]))) as z:
        warning = z.read("sample.txt").decode("utf-8-sig")
        assert warning in result.notices
        assert ("本次前期对应归档后期" if reverse else "本次前期对应归档前期") in warning
        assert "仅供演示" in warning


def test_K18_03_K01_04_one_pixel_matters_and_no_input_mutation(known):
    other = single([[10, 10, 10, 255], [10, 255, 10, 9]], name="改动.tif")
    rows = [other, known[1]]
    contents = [f.content for f in rows]
    reply = execute("rs.change", Q, rows)
    assert reply.result["sampleScenes"] == {"after": "after"}
    assert [f.content for f in rows] == contents
    changed = single([[10, 10, 10, 255], [10, 255, 10, 8]], name="另一期.tif")
    ordinary = execute("rs.change", Q, [other, changed])
    assert not ordinary.error and "sampleScenes" not in ordinary.result
    with ZipFile(io.BytesIO(base64.b64decode(ordinary.result["archive"]))) as z:
        assert "sample.txt" not in z.namelist()


def test_K18_03_K01_04_disclose_roles_after_reopen_and_recheck(tmp_path, known):
    root = tmp_path / "目标影像.smartapp"
    service = Service(Project(root))
    key = service.db.create()
    state = run(service, key, "比较两期影像，第1波段，阈值5", known)
    assert state["current"]["demo"] and "示例" in state["entries"][-1]["answer"]
    service = Service(Project(root))
    next_state = run(service, key, "阈值改成4")
    assert next_state["current"]["demo"]
    assert ProjectRef(service.db.path, key).trace(None)[-1]["sampleScenes"] == {
        "before": "before",
        "after": "after",
    }
    assert run(service, key, "核对本次对话")["entries"][-1]["audit"]["versions"] == 2
