"""Run archive B's two 3×2 scenes through the registry and verify resource lifetime."""

import base64
import io

import numpy as np
import pytest
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute


def thermal(value, *, unit="K", scale=0.5, offset=3, west=500000):
    xml = "<GDALMetadata>"
    for b, values in enumerate((("S1", "DN", 1, 0), ("S2", unit, scale, offset))):
        for key, attribute in zip(("description", "unittype", "scale", "offset"), values, strict=True):
            xml += f'<Item name="{key.upper()}" role="{key}" sample="{b}">{attribute}</Item>'
    xml += "</GDALMetadata>"
    tags = [
        (42112, "s", 0, xml, False),
        (33550, "d", 3, (4, 2, 0), False),
        (33922, "d", 6, (0, 0, 0, west, 3321000, 0), False),
        (34735, "H", 16, (1, 1, 0, 3, 1024, 0, 1, 1, 1025, 0, 1, 1, 3072, 0, 1, 4547), False),
    ]
    raw = io.BytesIO()
    values = np.full((2, 3, 2), 40, dtype="uint8")
    values[:, :, 1] = value
    tif.imwrite(
        raw, values, photometric="minisblack", planarconfig="contig", metadata=None, extratags=tags
    )
    return File(name=f"第{value}期.tif", content=base64.b64encode(raw.getvalue()).decode())


@pytest.fixture
def scenes(monkeypatch):
    seen = []

    def capture(raw):
        stream = io.BytesIO(raw)
        seen.append(stream)
        return stream

    # TiffFile does not own the passed stream. Keep it alive past the call,
    # so implicit garbage collection cannot hide a missing close.
    monkeypatch.setattr("sa_data.bands.BytesIO", capture)
    monkeypatch.setattr("sa_data.raster_review.BytesIO", capture)
    return seen


@pytest.mark.parametrize(("band", "unit", "gain", "bias"), [(1, "DN", 1, 0), (2, "K", 0.5, 3)])
def test_K18_03_local_pair_metadata_is_independent(band, unit, gain, bias, scenes):
    files = [thermal(90), thermal(110)]
    for _ in range(2):
        reply = execute("rs.check_pair", {"band": band}, files)
        assert not reply.error and reply.outcome == "unchanged"
        data = reply.result
        assert data["bounds"] == [500000, 3320996, 500012, 3321000]
        assert data["cellSize"] == [4, 2] and data["pixelArea"] == 8
        assert (data["unit"], data["scale"], data["offset"]) == (unit, gain, bias)
        assert [v["name"] for v in data["inputs"]] == [v.name for v in files]
        data["bounds"].clear()
        data["inputs"][0]["name"] = "改动"
        data["cellSize"].reverse()
        assert all(handle.closed for handle in scenes)
    assert len(scenes) == 4


@pytest.mark.parametrize(
    ("band", "other", "code", "opened"),
    [
        (0, {}, "params", 0),
        (-1, {}, "params", 0),
        (True, {}, "params", 0),
        (3, {}, "band_range", 2),
        (2, {"scale": 1}, "pair_calibration", 2),
        (2, {"offset": 4}, "pair_calibration", 2),
        (2, {"unit": "DN"}, "pair_calibration", 2),
        (2, {"west": 500004}, "pair_grid", 2),
    ],
)
def test_K18_03_failure_closes_both_inputs(band, other, code, opened, scenes):
    response = execute("rs.check_pair", {"band": band}, [thermal(90), thermal(110, **other)])
    assert response.error == code and not response.result
    assert len(scenes) == opened and all(handle.closed for handle in scenes)


def test_K18_03_invalid_second_scene_closes_first(scenes):
    broken = File(name="后期.tif", content=base64.b64encode(b"invalid").decode())
    response = execute("rs.check_pair", {"band": 1}, [thermal(90), broken])
    assert response.error == "raster"
    assert len(scenes) == 2 and all(stream.closed for stream in scenes)


def test_K18_03_pair_readback_closes_input_and_output(scenes):
    reply = execute("rs.change", {"band": 2, "threshold": 5}, [thermal(90), thermal(110)])
    assert not reply.error
    assert len(scenes) == 4 and all(stream.closed for stream in scenes)
    assert reply.result["stats"]["changed"] == 6
