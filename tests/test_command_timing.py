"""A shorter refusal or a changed export is not a speed improvement."""

import json
from unittest.mock import patch

import pytest
from sa_spec.models import Reply
from time_commands import cases, measure, verify


def test_K18_03_RS_D04_K02_02_timing_uses_complete_replies_and_all_cases():
    runs = measure(cases(), 1)
    assert {r["command"] for r in runs.values()} == {
        "data.check",
        "gis.buffer",
        "rs.ndvi",
        "rs.change",
        "rs.zonal",
    }
    assert len(runs) == 7
    for entry in runs.values():
        assert 0 < entry["medianMs"] == entry["minMs"] == entry["maxMs"]
        assert len(entry["input"]) == len(entry["reply"]) == 64
    verify(runs, runs)
    for key in ("input", "reply", "command"):
        copy = json.loads(json.dumps(runs))
        next(iter(copy.values()))[key] = "different"
        with pytest.raises(ValueError):
            verify(copy, runs)
    with pytest.raises(ValueError):
        verify({}, runs)
    with pytest.raises(ValueError):
        verify(runs, dict(list(runs.items())[1:]))


def test_RS_D04_K18_03_refusal_or_changed_inner_export_aborts():
    scene = {"small": ("rs.change", {}, [])}
    original = Reply(result={"archive": "first"}, outcome="changed")
    changed = Reply(result={"archive": "different"}, outcome="changed")
    for bad in [Reply(error="raster"), changed]:
        with patch("time_commands.execute", side_effect=[original, bad]), pytest.raises(ValueError):
            measure(scene, 1)
    with patch("time_commands.execute", return_value=Reply(error="crs")), pytest.raises(ValueError):
        measure(scene, 1)
    with pytest.raises(ValueError):
        measure(scene, 0)
