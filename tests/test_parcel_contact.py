"""Retain the archive's point/edge and near-edge examples without importing its area tolerance."""

import math

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, layer
from test_lineage import run


def touching(other):
    parts = []
    for left, bottom, right, top in [(0, 0, 10, 10), other]:
        parts.append(
            [
                [
                    [500000 + x, 3320000 + y]
                    for x, y in [
                        (left, bottom),
                        (left, top),
                        (right, top),
                        (right, bottom),
                        (left, bottom),
                    ]
                ]
            ]
        )
    doc = layer("地块", "Polygon", parts)
    return [layer("水源", "Point", [[500000, 3320000]]), doc]


@pytest.mark.parametrize("other", [(10, 0, 20, 10), (10, 10, 20, 20), (10 + 5e-10, 0, 20, 10)])
def test_K18_03_unchanged_edge_corner_and_gap(other):
    data = touching(other)
    inspected = execute("data.parcel_check", {}, data[1:])
    assert not inspected.error and inspected.result["layers"][0]["count"] == 2
    assert execute("gis.buffer", Q, data).result["count"] == 2


@pytest.mark.parametrize(
    "other",
    [
        (0, 0, 10, 10),
        (2, 2, 3, 3),
        (5, 5, 12, 12),
        (10 - 2e-9, 0, 20, 10),
        (10 - 5e-10, 0, 20, 10),
        (math.nextafter(500010, -math.inf) - 500000, 0, 20, 10),
    ],
)
def test_K18_03_K01_03_interiors_are_not_rounded_to_a_shared_edge(other):
    data = touching(other)
    original = data[1].content
    inspected = execute("data.parcel_check", {}, data[1:])
    assert inspected.error == "overlap" and not inspected.result
    (message,) = inspected.notices
    assert "第 1 个" in message and "第 2 个" in message
    assert "共边" in message and "共点" in message and "微小" in message
    assert message.count("内部重叠") == 1
    assert execute("data.check", {}, data[1:]).result["layers"][0]["detail"] == message
    measured = execute("gis.buffer", Q, data)
    assert measured.error == "overlap" and measured.notices == [message] and not measured.result
    assert original == data[1].content


def test_K18_03_K03_01_corrected_boundary_creates_the_first_version(tmp_path):
    root = tmp_path / "核对相交.smartapp"
    app = Service(Project(root))
    key = app.db.create()
    words = "离水源500米以内的地块有哪些"
    blocked = run(app, key, words, touching((10 - 5e-10, 0, 20, 10)))
    assert not blocked["current"] and "微小" in blocked["entries"][-1]["problems"][0]
    fixed = run(Service(Project(root)), key, words, touching((10, 0, 20, 10)))["current"]
    assert fixed["version"] == 1 and fixed["count"] == 2
