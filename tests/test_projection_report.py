"""The projection recommendation never replaces an explicit calculation choice."""

import pytest
from sa_crs import guide
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_buffer_guide import layers

from tools import replay_migrated


def test_K18_03_projection_contract_is_pinned():
    record = replay_migrated.SUITES["test_projection_contract.py"]
    assert record.digest == "a02029ed8ae6570e1aed1d60ca6843238d3b8e46f127e6755e1308e92929edc8"
    assert record.new == "from sa_crs import guide"


def test_K18_03_K02_02_returned_extents_are_distinct_from_source_and_other_layers():
    bounds = [114.11, 30.0, 114.12, 30.1]
    output = guide.common(4490, bounds, bounds, 100)
    output["sites"].clear()
    assert bounds == [114.11, 30.0, 114.12, 30.1] == output["parcels"]
    output["candidate"]["limits"].clear()
    assert len(guide.common(4490, bounds, bounds, 100)["candidate"]["limits"]) == 4


@pytest.mark.parametrize(
    "target,candidate,text", [(32650, 32650, "与计算投影一致"), (3857, 32650, "与计算投影不同，请复核")]
)
def test_K18_03_K02_01_buffer_reports_advice_relative_to_actual_plan(target, candidate, text):
    params = {"source": 4326, "epsg": target, "radius": 100, "unit": "m", "side": "all", "title": "范围"}
    reply = execute("gis.buffer", params, layers(4326, 117.0, 30.0))
    assert not reply.error and reply.result["crs"] == target
    review = reply.result["projectionGuide"]
    assert review["candidate"]["epsg"] == candidate
    (notice,) = [n for n in reply.notices if "实际计算 EPSG:" in n]
    assert f"实际计算 EPSG:{target}" in notice and f"候选 EPSG:{candidate}" in notice and text in notice
    assert (
        guide.report(
            guide.parameters(params),
            {"embedded": True, "geographic_bounds": review["sites"]},
            {"embedded": True, "geographic_bounds": review["parcels"]},
        )
        == notice
    )


@pytest.mark.parametrize(
    "field,bad",
    [
        ("epsg", 4547.5),
        ("source", "4490"),
        ("radius", True),
        ("radius", "100"),
        ("radius", float("nan")),
    ],
)
def test_K18_03_invalid_advice_parameters_rejected_before_lookup(field, bad):
    with pytest.raises(Issue):
        guide.parameters({"source": 4490, "epsg": 4547, "radius": 100, field: bad})


def test_K02_02_unavailable_transform_does_not_issue_advice(monkeypatch):
    monkeypatch.setattr(guide, "vector_transformer", lambda *_: None)
    reply = execute("gis.buffer_projection", {"source": 4490, "radius": 100}, layers())
    assert not reply.error and reply.result["candidate"] is None
    assert "人工复核" in reply.result["reason"]
