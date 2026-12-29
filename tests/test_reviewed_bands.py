"""An explicit product check applies only to this pair, this scene and this version."""

import base64
import io
from zipfile import ZipFile

import pytest
import tifffile as tif
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_ndvi import scene

REQUEST = "计算NDVI，红光第1层，近红外第2层"
REVIEW = "已核对产品说明，" + REQUEST
PAIR = {"red_band": 1, "nir_band": 2}


@pytest.mark.parametrize("prefix", ["已核对产品说明", "已核实波段用途", "我已核对产品说明"])
def test_RS_F02_K07_03_explicit_product_review(prefix):
    query = parse(prefix + "，" + REQUEST, None, True)
    assert query.action == "ndvi" and query.query == PAIR | {"reviewed_bands": True}
    assert parse(REQUEST, None, True).query == PAIR


@pytest.mark.parametrize(
    "invalid",
    [
        "未核对产品说明，" + REQUEST,
        "请核对产品说明，" + REQUEST,
        "已核对产品说明，计算NDVI，红光第1层",
        "已核对产品说明，计算NDVI",
        REVIEW + "，然后按地块统计",
    ],
)
def test_RS_F02_K07_03_never_infer_explicit_review(invalid):
    with pytest.raises(Issue):
        parse(invalid, None, True)


def test_RS_F02_K18_03_both_roles_recorded_in_raster_and_history(tmp_path):
    path = tmp_path / "复核.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    source = scene()
    raw = source.content
    first = run(app, k, REQUEST, [source])
    assert not first["current"] and first["pending"]
    final = run(app, k, REVIEW)
    result = final["current"]
    assert result and result["version"] == 1 and result["stats"]["mean"] == pytest.approx(-0.125)
    assert "标注" in final["entries"][-1]["answer"]
    assert result["labelledBands"] == {"red_band": 2, "nir_band": 1}
    assert result["origins"]["reviewed_bands"] == {
        "source": "user",
        "value": True,
        "quote": "已核对产品说明",
        "turn": 2,
    }
    assert source.content == raw
    app = Service(Project(path))
    ref = ProjectRef(app.db.path, k)
    renamed = run(app, k, "标题改成复核影像")["current"]
    assert renamed["origins"]["reviewed_bands"] == result["origins"]["reviewed_bands"]
    bundle = execute("rs.ndvi_archive", {"version": 1}, [], workspace=ref)
    assert not bundle.error
    with ZipFile(io.BytesIO(base64.b64decode(bundle.result["archive"]))) as z:
        report = z.read("band_review.txt").decode("utf-8-sig")
        assert "标注" in report and "红光第 2 层" in report and "红光第 1 层" in report
        with tif.TiffFile(io.BytesIO(z.read("ndvi.tif"))) as tif_data:
            note = tif_data.pages[0].tags[42112].value
            assert "labelled_red_band" in note and "labelled_nir_band" in note
    updated = run(app, k, "计算NDVI", [source])["current"]
    assert updated["stats"]["mean"] == pytest.approx(0.125)
    assert "reviewed_bands" not in updated["query"] and "labelledBands" not in updated


def test_RS_F02_K18_03_manual_selection_does_not_override_unrelated_labels():
    assert execute("rs.ndvi", PAIR, [scene()]).error == "band_disagreement"
    for q in [
        PAIR | {"named_pair": True},
        {"red_band": 1},
        {},
        {"nir_band": 2},
        {"red_band": 1, "nir_band": 1},
    ]:
        reply = execute("rs.ndvi", q | {"reviewed_bands": True}, [scene()])
        assert reply.error and not reply.result
    broken = scene(labels=("Red", "Red"))
    blocked = execute("rs.ndvi", PAIR | {"reviewed_bands": True}, [broken])
    assert blocked.error == "band_disagreement" and not blocked.result
