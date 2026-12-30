"""A partial registry record cannot authorize an otherwise plausible recommendation."""

from types import SimpleNamespace

import pytest
from pyproj.enums import PJType
from sa_crs import guide
from sa_spec import zh
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_buffer_guide import layers


@pytest.fixture(autouse=True)
def clear_guide():
    guide._zones.cache_clear()
    yield
    guide._zones.cache_clear()


@pytest.fixture(scope="module")
def source():
    return next(
        r
        for r in guide.query_crs_info(auth_name="EPSG", pj_types=PJType.PROJECTED_CRS)
        if r.code == "4547"
    )


@pytest.mark.parametrize(
    "fault",
    [
        "auth_name",
        "name",
        "area_of_use",
        "bounds",
        "code",
        "deprecated",
        "unclear",
        "no_item",
        "no_result",
    ],
)
def test_K02_01_K18_03_incomplete_record_does_not_hide_valid_manual_projection(
    source, monkeypatch, fault
):
    missing = source._asdict()
    if fault == "bounds":
        missing["area_of_use"] = SimpleNamespace()
    elif fault == "unclear":
        missing["deprecated"] = None
    else:
        missing.pop(fault, None)
    row = None if fault == "no_item" else SimpleNamespace(**missing)
    pool = None if fault == "no_result" else [row]
    monkeypatch.setattr(guide, "query_crs_info", lambda **_: pool)
    params = {"source": 4490, "radius": 100}
    advice = execute("gis.buffer_projection", params, layers())
    assert not advice.error and advice.result["candidate"] is None
    assert advice.result["reason"] == zh.GUIDE_UNAVAILABLE
    with pytest.raises(Issue, match="crs"):
        guide.point_candidate(4490, [114, 30, 114, 30])
    selected = execute(
        "gis.buffer", {**params, "epsg": 4547, "unit": "m", "side": "all", "title": "指定投影"}, layers()
    )
    assert not selected.error and selected.result["crs"] == 4547
    assert selected.result["projectionGuide"]["candidate"] is None
    assert any(zh.GUIDE_UNAVAILABLE in s for s in selected.notices)
    assert guide._zones.cache_info().currsize == 0
    pool = [source]
    assert execute("gis.buffer_projection", params, layers()).result["candidate"]["epsg"] == 4547
    assert guide._zones.cache_info().currsize == 1
