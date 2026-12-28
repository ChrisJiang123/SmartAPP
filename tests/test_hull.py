import base64
from itertools import combinations, product

import numpy as np
import pytest
from sa_crs.hull import classify
from sa_spec.models import File
from sa_tools.registry import execute
from test_helmert import Q, points, sample


def test_K02_04_three_controls_have_no_enclosed_volume():
    lines = points().splitlines()
    del lines[4]
    f = File(name="common.csv", content=base64.b64encode("\n".join(lines).encode()).decode())
    reply = execute("survey.helmert", Q, [f])
    assert reply.result["stats"]["spaceOutside"] is None
    assert [row["spacePosition"] for row in reply.result["rows"][3:]] == ["flat"] * 4
    assert any("无法判断三维外推" in text for text in reply.notices)


def oracle(controls, checks):
    # Independent exhaustive supporting triangles over small integral fixtures.
    planes = []
    for a, b, c in combinations(controls, 3):
        n = np.cross(b - a, c - a)
        if not np.any(n):
            continue
        offsets = (controls - a) @ n
        if np.max(offsets) == 0:
            planes.append((n, a @ n))
        elif np.min(offsets) == 0:
            planes.append((-n, -(a @ n)))
    labels = []
    for p in checks:
        offset = max(p @ n - d for n, d in planes)
        labels.append("outside" if offset > 0 else "boundary" if offset == 0 else "inside")
    return labels


def test_K02_04_spatial_control_hull_matches_all_supporting_triangles():
    rng = np.random.default_rng(481)
    for _ in range(40):
        controls = rng.integers(-3, 4, (12, 3))
        checks = np.vstack((rng.integers(-4, 5, (24, 3)), controls))
        expected = oracle(controls, checks)
        for order in (controls, controls[::-1], rng.permutation(controls)):
            assert classify(np.vstack((order, checks)).astype(float), len(controls)) == expected


def test_K02_04_hull_coplanar_edges_and_last_bit():
    controls = list(product([-1.0, 1.0], repeat=3)) + [(0, 0, 1), (0, 1, 1), (1, 1, 1)]
    checks = [
        (0, 0, 0),
        (1, 0, 0),
        (1, 1, 0),
        (1, 1, 1),
        (2, 1, 0),
        (np.nextafter(1.0, 0.0), 0, 0),
        (np.nextafter(1.0, 2.0), 0, 0),
    ]
    assert classify(np.array(controls + checks), len(controls)) == [
        "inside",
        "boundary",
        "boundary",
        "boundary",
        "outside",
        "inside",
        "outside",
    ]
    assert classify(np.array(controls + checks), 4) == ["flat"] * (len(controls + checks) - 4)


@pytest.mark.parametrize("variant", ["translation_scale", "position_vector", "coordinate_frame"])
def test_K02_04_spatial_extrapolation_detected_within_planar_hull(variant):
    response = execute("survey.helmert", Q | {"variant": variant}, [sample(variant)])
    stats = response.result["stats"]
    rows = response.result["rows"]
    assert stats["spaceOutside"] == 4 and stats["outside"] == 1
    assert any("三维外推 4" in text for text in response.notices)
    assert rows[4]["position"] == "inside" and rows[4]["spacePosition"] == "outside"
    assert [r["spacePosition"] for r in rows] == ["control"] * 4 + ["outside"] * 4
