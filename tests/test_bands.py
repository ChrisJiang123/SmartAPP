import base64
import hashlib
import io
import json
from xml.etree import ElementTree as ET

import numpy as np
import pytest
import tifffile
from sa_agent.work import Service
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_cli import invoke
from test_service import ready


def image(labels, *, tags=None, planar="separate", tile=False, missing=False):
    count = len(labels)
    data = np.stack(
        [np.arange(18 * 17, dtype=np.float32).reshape(18, 17) + i * 500 for i in range(count)]
    )
    if missing:
        data[0, 0, 1] = -9999
        data[0, 0, 2] = np.nan
        data[-1, :, :] = -9999
    meta = ET.Element("GDALMetadata")
    for i, label in enumerate(labels):
        if label:
            ET.SubElement(
                meta, "Item", name="DESCRIPTION", sample=str(i), role="description"
            ).text = label
    for k, v in (tags or {}).items():
        ET.SubElement(meta, "Item", name=k).text = v
    extra = []
    if len(meta):
        extra.append((42112, "s", 0, ET.tostring(meta, encoding="ascii", xml_declaration=False), False))
    if missing:
        extra.append((42113, "s", 0, "-9999", False))
    raw = io.BytesIO()
    tifffile.imwrite(
        raw,
        data if planar == "separate" else data.transpose(1, 2, 0),
        planarconfig=planar,
        photometric="minisblack",
        metadata=None,
        extratags=extra,
        tile=(16, 16) if tile else None,
        rowsperstrip=None if tile else 5,
        compression="deflate",
    )
    return File(name="B04第4层.tif", content=base64.b64encode(raw.getvalue()).decode())


@pytest.mark.parametrize("red", [1, 3, 4])
def test_RS_F02_label_not_number(red):
    labels = ["B02", "B08", "B03", "B11"]
    labels[red - 1] = "B04"
    f = image(labels)
    original = f.content
    assert not describe("rs.bands")["modifies"]
    res = execute("rs.bands", {"named_pair": True}, [f])
    assert res.outcome == "unchanged" and not res.error and f.content == original
    assert res.result["selected"] == {"red_band": red, "nir_band": 2}
    assert res.result["origin"] == "labels" and res.result["layers"][red - 1]["names"] == ["B04"]
    assert res.result["sha256"] == hashlib.sha256(base64.b64decode(original)).hexdigest()
    assert not execute("rs.bands", {}, [f]).result["selected"]


@pytest.mark.parametrize("planar", ["separate", "contig"])
@pytest.mark.parametrize("tile", [True, False])
def test_RS_F02_unknown_statistics(planar, tile):
    f = image([None] * 4, planar=planar, tile=tile, missing=True)
    r = execute("rs.bands", {}, [f])
    assert not r.error and not r.result["selected"] and r.result["reason"]
    first, second, _, last = r.result["layers"]
    assert first["stats"]["valid"] == 304 and first["stats"]["min"] == 0
    assert first["stats"]["mean"] == pytest.approx((305 * 306 / 2 - 3) / 304)
    assert second["stats"] == {"valid": 306, "min": 500, "max": 805, "mean": 652.5}
    assert last["stats"] == {"valid": 0, "min": None, "max": None, "mean": None}


@pytest.mark.parametrize(
    ("names", "red", "nir"),
    [
        (("B04", "B08"), 1, 2),
        (("蓝光", "B08 NIR", "B04 Red", "B8A"), 3, 2),
        (("NIR (B08)", "Red Edge", "B02", "Ｂ０４ 红光"), 4, 1),
    ],
)
def test_RS_F02_archive_order(names, red, nir):
    result = execute("rs.bands", {"named_pair": True}, [image(names)]).result
    assert result["selected"] == {"red_band": red, "nir_band": nir}
    assert all(layer["stats"] is None for layer in result["layers"])


def test_RS_F02_gdal_escaped_metadata():
    bands = [{"name": "B08", "common_name": "nir"}, {"name": "B04", "common_name": "red"}]
    f = image([None, None], tags={"eo": "bands=" + json.dumps(bands).replace('"', "&quot;")})
    assert execute("rs.bands", {}, [f]).result["selected"] == {"red_band": 2, "nir_band": 1}


def test_RS_F02_gdal_mask_and_nodata():
    data = np.stack([np.arange(260, dtype=float), np.full(260, -99.0)]).reshape(2, 1, -1)
    data[0, 0, :3] = [-99, np.inf, np.nan]
    mask = np.ones((1, 260), dtype=bool)
    mask[0, 3] = False
    raw = io.BytesIO()
    with tifffile.TiffWriter(raw) as writer:
        writer.write(
            data.transpose(1, 2, 0),
            photometric="minisblack",
            planarconfig="contig",
            metadata=None,
            extratags=[(42113, "s", 0, "-99", False)],
        )
        writer.write(mask, subfiletype=4, photometric="mask", metadata=None, compression="deflate")
    f = File(name="带掩膜.tif", content=base64.b64encode(raw.getvalue()).decode())
    first, second = execute("rs.bands", {}, [f]).result["layers"]
    assert first["stats"] == {"valid": 256, "min": 4, "max": 259, "mean": pytest.approx(131.5)}
    assert second["stats"] == {"valid": 0, "min": None, "max": None, "mean": None}


def test_RS_F02_embedded_wavelength_conflicts():
    tags = {
        "platform": "Sentinel-2A",
        "eo:bands": '[{"center_wavelength":0.8328},{"center_wavelength":0.6646}]',
    }
    wave = image([None, None], tags=tags)
    result = execute("rs.bands", {}, [wave]).result
    assert result["selected"] == {"red_band": 2, "nir_band": 1}
    assert result["layers"][1]["centerUm"] == "0.6646"
    assert result["origin"] == "wavelength"
    for data in (image(["Red", "NIR"], tags=tags), image(["红光", "红光", "近红外"])):
        result = execute("rs.bands", {}, [data]).result
        assert not result["selected"] and result["reason"]
    manual = {"red_band": 1, "nir_band": 2}
    assert execute("rs.bands", manual, [wave]).error == "band_disagreement"


@pytest.mark.parametrize(
    "params",
    [{"red_band": 0}, {"red_band": 2}, {"red_band": 2, "nir_band": 2}, {"red_band": 5, "nir_band": 1}],
)
def test_RS_F02_bad_manual_pair(params):
    assert execute("rs.bands", params, [image([None] * 4)]).error in {
        "params",
        "band_range",
        "band_same",
    }


def test_RS_F02_dialogue_and_cli(tmp_path):
    path = tmp_path / "影像.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    f = image([None] * 4)
    app.submit(k, "识别红光和近红外", [f])
    state = ready(app, k)
    assert state["pending"] and not state["current"] and "第几层" in state["entries"][-1]["answer"]
    assert len(state["entries"][-1]["bands"]["layers"]) == 4
    app = Service(Project(path))
    app.submit(k, "红光第6层，近红外第1层", [])
    assert ready(app, k)["pending"]
    app.submit(k, "红光第3层，近红外第1层", [])
    done = ready(app, k)
    assert done["entries"][-1]["bands"]["origin"] == "user" and done["pending"]
    assert "第 3 层" in done["entries"][-1]["answer"]
    saved = app.db.files(done["pending"])[0]
    assert saved == [f]
    p = tmp_path / "试验.tiff"
    p.write_bytes(base64.b64decode(image(["NIR", "Red"]).content))
    code, reply = invoke("rs.bands", "--params", json.dumps({}), "--input", str(p))
    assert code == 0 and reply["results"][0]["result"]["selected"] == {"nir_band": 1, "red_band": 2}


def test_RS_F02_manual_partial_label_must_agree():
    source = image(["Blue", "NIR", None, "Green"])
    for red, nir in [(1, 2), (3, 4), (2, 3)]:
        result = execute("rs.bands", {"red_band": red, "nir_band": nir}, [source])
        assert result.error == "band_disagreement"
    assert execute("rs.bands", {"red_band": 3, "nir_band": 2}, [source]).result["origin"] == "user"


def test_RS_F02_code_search_does_not_invent_a_sensor(tmp_path):
    app = Service(Project(tmp_path / "波段.smartapp"))
    f = image(["B08", "B04"])
    k = app.db.create()
    app.submit(k, "B04 和 B08 分别在第几层", [f])
    entry = ready(app, k)["entries"][-1]
    assert "B04 在第 2 层" in entry["answer"] and "红光" not in entry["answer"]
    assert entry["bands"]["namedPair"]
    app.submit(k, "查看影像波段", [])
    assert not ready(app, k)["entries"][-1]["bands"]["selected"]


def test_RS_F02_conflict_prompts_metadata_review_not_layer_guess(tmp_path):
    app = Service(Project(tmp_path / "冲突.smartapp"))
    k = app.db.create()
    app.submit(k, "检查波段", [image(["Red", "Red", "NIR"])])
    entry = ready(app, k)["entries"][-1]
    assert not entry["bands"]["selected"] and not entry["bands"]["canChoose"]
    assert "第几层" not in entry["answer"] and "复核" in entry["answer"]


def test_RS_F02_bad_input_fails_closed():
    for f in [File(name="b.tif", content="!!!!"), File(name="test.tif", content="aGVsbG8=")]:
        assert execute("rs.bands", {}, [f]).error == "raster"
