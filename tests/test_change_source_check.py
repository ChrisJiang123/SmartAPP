"""The change mask and the CSV must belong to the original ordered pair."""

import numpy as np
import pytest
from sa_agent.work import Service
from sa_data import change
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q, demo, pair
from test_lineage import run
from test_zonal import PARAMS, parcels


@pytest.mark.parametrize(
    "fault",
    [
        "reversed",
        "different",
        "threshold",
        "scale",
        "delta",
        "class",
        "window",
        "mask",
        "roles",
        "counts",
        "extra",
        "boolean",
        "dtype",
        "shape",
        "edge",
        "invalid",
        "reorder",
    ],
)
def test_K18_03_pair_check_precedes_zip_and_rejects_consistent_wrong_results(monkeypatch, fault):
    calculate = change.compare

    def alter(before, after, scale, threshold, step, zones):
        if fault == "reversed":
            return calculate(after, before, scale, threshold, step, zones)
        if fault == "different":
            before = before.copy()
            before[0, 2] += 10
        if fault == "threshold":
            threshold += 1
        if fault == "scale":
            scale = -scale
        delta, categories, stats = calculate(before, after, scale, threshold, step, zones)
        if fault == "delta":
            delta[0, 0] = np.nextafter(delta[0, 0], 0)
        if fault == "class":
            categories[0, 1] = 1
        if fault == "edge":
            categories[256, 256] = 255
        if fault == "window":
            stats["windows"] += 1
        if fault == "roles":
            stats["afterInvalid"] -= 1
            stats["beforeInvalid"] += 1
        if fault == "extra":
            stats["unexpected"] = 0
        if fault == "boolean":
            stats["windows"] = True
        if fault == "dtype":
            delta = delta.astype("float32")
        if fault == "shape":
            delta = delta.T
        if fault == "counts":
            stats["increase"] -= 1
            stats["decrease"] += 1
        if fault == "mask":
            delta[1, 1] = 0
        if fault == "invalid":
            delta[1, 1] = np.inf
        if fault == "reorder":
            categories[0, 0], categories[0, 1] = categories[0, 1], categories[0, 0]
            delta[0, 0], delta[0, 1] = delta[0, 1], delta[0, 0]
        return delta, categories, stats

    monkeypatch.setattr(change, "compare", alter)
    result = execute("rs.change", Q, demo() if fault == "edge" else pair())
    assert result.error == "raster_review" and result.outcome == "projectUnchanged" and not result.result


@pytest.mark.parametrize("target", ["difference", "classification"])
@pytest.mark.parametrize("damage", ["metadata", "origin", "value"])
def test_K18_03_change_output_verify_independent_of_writer(target, damage, monkeypatch):
    write = change.geotiff

    def faulty(values, plane, tags, nodata):
        if (target == "classification") == (values.dtype == np.uint8):
            if damage == "value":
                values[0, 0] = 0
            if damage == "metadata":
                tags[1].text = "not the declared expression"
            if damage == "origin":
                plane.extent[3] -= 1
        return write(values, plane, tags, nodata)

    monkeypatch.setattr(change, "geotiff", faulty)
    report = execute("rs.change", Q, pair())
    assert report.error == "raster_review" and not report.result


def test_K18_03_wrong_pair_cannot_advance_to_zones_or_replace_version(tmp_path, monkeypatch):
    app = Service(Project(tmp_path / "变化.smartapp"))
    key = app.db.create()
    text = "比较两期影像，第 1 波段，阈值 5"
    original = run(app, key, text, pair())["current"]
    assert original["stats"]["changed"] == 2
    prev = app.db.raster(key, 1, archive=True)
    compare = change.compare

    def reversed_pair(a, b, *args):
        return compare(b, a, *args)

    with monkeypatch.context() as ctx:
        ctx.setattr(change, "compare", reversed_pair)
        blocked = run(app, key, text, pair())
        assert blocked["current"] == original and "回读" in blocked["entries"][-1]["answer"]
        assert prev == app.db.raster(key, 1, archive=True)
        with pytest.raises(KeyError):
            app.db.raster(key, 2, archive=True)
        zonal = execute("rs.zonal", PARAMS, [*pair(), parcels([(0, -20, 40, 0)])])
        assert zonal.error == "raster_review" and not zonal.result
    assert run(app, key, text, pair())["current"]["version"] == 2
