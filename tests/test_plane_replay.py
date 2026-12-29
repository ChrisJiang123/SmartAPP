"""The archive adapter must check both modules and compare every check point."""

import hashlib
from copy import deepcopy

import pytest
import replay_plane
from sa_tools.registry import execute
from test_plane_oracle import data, network
from test_survey import Q


def test_K18_03_check_both_sources_before_building_the_plane_reference(monkeypatch):
    items = {k: k.encode() for k in replay_plane.HASHES}
    assert set(items) == {"smartgis/survey.py", "smartgis/survey_points.py"}
    monkeypatch.setattr(
        replay_plane, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in items.items()}
    )
    for bad in items:
        with pytest.raises(ValueError, match="摘要"):
            replay_plane.prepare(
                lambda name, changed=bad: items[name] + (b"!" if changed == name else b"")
            )


def test_K18_03_archive_projection_includes_all_points_and_all_fields():
    result = execute("survey.fit", Q, [data(network(15))]).result
    values = replay_plane.projection(result)
    assert len(values["residuals.csv"]) == len(values["check_distribution.csv"]) == 4
    assert len(values["statistics"]) == 5
    assert values["transform.json"]["checks"] == 4
    assert values["transform.json"]["controls"] == 8
    assert values["transform.json"]["epsg"] == 4547
    assert values["transform.json"]["datum"] == Q["datum"]
    for key in ("deltaH", "deltaE", "deltaN", "horizontal", "outsideM", "position", "id"):
        edited = deepcopy(result)
        edited["rows"][-1][key] = None
        assert replay_plane.projection(edited) != values
