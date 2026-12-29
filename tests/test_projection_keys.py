"""A GeoTIFF projection code and redundant numerical keys must agree."""

import base64
import io

import numpy as np
import pytest
import tifffile as tif
from sa_spec.models import File
from sa_tools.registry import execute


def explicit(code, values, *, angular=9102, extras=(), dtype="d", numbers=True):
    fields = [
        (1024, 0, 1, 1),
        (1025, 0, 1, 1),
        (2054, 0, 1, angular),
        (3072, 0, 1, code),
        (3076, 0, 1, 9001),
    ]
    fields.extend((key, 34736, 1, i) for i, key in enumerate(values))
    fields.extend(extras)
    keys = (1, 1, 1, len(fields), *(v for line in sorted(fields) for v in line))
    tags = [
        (33550, "d", 3, (10, 10, 0), False),
        (33922, "d", 6, (0, 0, 0, 500000, 3321000, 0), False),
        (34735, "H", len(keys), keys, False),
    ]
    if values and numbers:
        tags.append((34736, dtype, len(values), tuple(values.values()), False))
    raw = io.BytesIO()
    tif.imwrite(
        raw,
        np.full((3, 4, 2), 5, dtype="uint8"),
        photometric="minisblack",
        planarconfig="contig",
        metadata=None,
        extratags=tags,
    )
    return File(name="分带.tif", content=base64.b64encode(raw.getvalue()).decode())


def measure(item):
    return execute("rs.ndvi", {"nir_band": 1, "red_band": 2}, [item])


@pytest.mark.parametrize(
    "code,longitude,north,scale",
    [(4547, 114, 0, 1), (32650, 117, 0, 0.9996), (32750, 117, 10000000, 0.9996)],
)
def test_K18_03_K02_02_redundant_geokeys_match_epsg(code, longitude, north, scale):
    # Store doubles in a different order from directory keys.
    params = {3092: scale, 3082: 500000, 3083: north, 3080: longitude, 3081: 0, 3077: 1}
    for values in [params, {}, *({k: v} for k, v in params.items())]:
        reply = measure(explicit(code, values))
        assert not reply.error and reply.result["stats"]["valid"] == 12
        assert reply.result["extent"] == [500000, 3320970, 500040, 3321000]


@pytest.mark.parametrize(
    "key,value,role",
    [
        (3080, 117, "中央经线"),
        (3081, 3, "原点纬度"),
        (3082, 38500000, "东偏移"),
        (3083, 10000000, "北偏移"),
        (3092, 0.9996, "比例"),
        (3077, 0.3048, "单位"),
    ],
)
def test_K18_03_K02_02_projection_metadata_disagreement_blocks_all_readers(key, value, role):
    sample = explicit(4547, {key: value})
    original = sample.content
    reply = measure(sample)
    assert reply.error == "grid" and not reply.result
    notice = reply.notices[0]
    assert role in notice and "EPSG:4547" in notice
    for action in ("data.summary", "data.check"):
        assert execute(action, {}, [sample]).result["layers"][0]["detail"] == notice
    for action, query in [("rs.check_pair", {"band": 1}), ("rs.change", {"band": 1, "threshold": 1})]:
        out = execute(action, query, [sample, explicit(4547, {})])
        assert out.error == "grid" and out.notices[0].startswith("前期") and notice in out.notices[0]
    assert sample.content == original


@pytest.mark.parametrize(
    "overrides",
    [
        {"numbers": False},
        {"dtype": "f"},
        {"angular": 9101},
        {"extras": [(3080, 34736, 1, 0)]},
        {"extras": [(3083, 34736, 1, 1)]},
        {"extras": [(3092, 34736, 2, 0)]},
        {"extras": [(3081, 0, 1, 0)]},
    ],
)
def test_K01_03_K18_03_missing_duplicate_or_malformed_origin(overrides):
    item = explicit(4547, {3080: 114}, **overrides)
    result = measure(item)
    assert result.error == "grid" and not result.result and result.notices


@pytest.mark.parametrize("number", [float("nan"), float("inf"), -float("inf")])
def test_K18_03_no_nonfinite_parameter(number):
    assert measure(explicit(4547, {3080: number})).error == "grid"
