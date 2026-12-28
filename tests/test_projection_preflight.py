"""Reject invalid input in the first stage before building the target transformer."""

import pytest
from sa_tools.registry import execute
from test_gis import layer
from test_projection import Q, points
from test_six_degree import points as strip_points


@pytest.mark.parametrize(
    "src,p",
    [
        (999999, [114, 30]),
        (4490, [114, 95]),
        (4490, [30, 114]),
        (4490, [117, 30]),
        (4526, [37500000, 3300000]),
        (4547, [38500000, 3300000]),
        (4547, [114, 30]),
        (4490, [114, -30]),
        (4498, [19500000, 3320113]),
        (4526, [500000, 3300000]),
        (4326, [114, 30]),
        (4490, [114, 30, 10]),
    ],
)
def test_K02_02_K07_03_first_stage_errors(src, p):
    steps = []
    report = execute("crs.project", Q, [layer("测点", "Point", [p], src)], step=steps.append)
    assert not report.result and report.error and report.outcome == "projectUnchanged"
    assert steps == [0]


def test_K07_03_projected_source_wrong_target_has_no_conversion_stage():
    steps = []
    files = strip_points(4547)
    r = execute("crs.project", Q | {"meridian": 120}, files, step=steps.append)
    assert r.error == "band" and steps == [0]
    steps.clear()
    assert not execute("crs.project", Q, points(), step=steps.append).error
    assert steps == [0, 1, 2]


@pytest.mark.parametrize("command", ["gis.near", "gis.buffer"])
@pytest.mark.parametrize("reverse", [True, False])
def test_K02_02_K07_03_bad_vector_is_checked_before_transforming_other_layer(command, reverse):
    from test_gis import Q as BUFFER
    from test_gis import files

    bad = layer("站点", "Point", [[37500000, 3300000]], 4526)
    docs = [bad, files()[1]]
    steps = []
    report = execute(command, BUFFER, docs[::-1] if reverse else docs, step=steps.append)
    assert report.error == "prefix" and steps == [0]
