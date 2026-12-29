"""No optional GIS libraries or sample data are needed to verify the adapter boundaries."""

import base64
from hashlib import sha256

import numpy as np
import pytest
import replay_professional as replay
from sa_spec.models import Issue
from test_change import pair
from test_coverage_export import covered
from test_gis import files
from test_survey import survey_points


def test_K18_03_all_sources_checked_before_collecting_any_test(monkeypatch):
    order = list(replay.DIGESTS)
    assert len(order) == 6
    parts = {name: name.encode() for name in order}
    monkeypatch.setattr(replay, "DIGESTS", {k: sha256(v).hexdigest() for k, v in parts.items()})
    for name in order:
        with pytest.raises(ValueError, match="摘要"):
            replay.prepare(lambda n, broken=name: parts[n] + (b"!" if n == broken else b""))


def test_K18_03_select_only_declared_sample_functions():
    data = "from other import application\nMAGIC = 1024\n\ndef sample():\n    return MAGIC\n\napplication()\n"
    assert replay.select(data, ("MAGIC", "sample")) == [
        "MAGIC = 1024",
        "def sample():\n    return MAGIC",
    ]
    with pytest.raises(ValueError):
        replay.select(data, ("missing",))
    with pytest.raises(ValueError):
        replay.select(data + "MAGIC = 10", ("MAGIC",))


def test_K18_03_registry_outputs_are_read_back_without_recalculating_answers():
    a, b = files()
    result, artifacts = replay.vector_job(
        {"sites": a.content.encode(), "parcels": b.content.encode()}, replay.settings("vector")
    )
    assert result["statistics"]["count"] == 0 and covered(artifacts["coverage.gpkg"]) == []
    before, after = pair()
    data = {"before": base64.b64decode(before.content), "after": base64.b64decode(after.content)}
    stats, images = replay.raster_job(data, {"band": 1, "threshold": 5})
    assert stats["statistics"]["area_m2"] == 200
    assert images["change.tif"] and images["difference.tif"]
    with pytest.raises(Issue):
        replay.raster_job(data, {"band": 2, "threshold": 5})
    table = survey_points(legacy=True, check_shift=0.03)
    report, _ = replay.survey_job({"points": table.encode()}, replay.settings("survey"))
    assert report["statistics"]["rmse_xy_m"] == pytest.approx(0.03)
    assert report["statistics"]["parameters"]["dz"] == pytest.approx(0.45)
    assert np.isfinite(report["statistics"]["rmse_z_m"])
