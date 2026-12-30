"""Only the developer comparison projects the current result onto the archived review schema."""

from hashlib import sha256

import pytest
import replay_survey_review as review
from sa_tools.registry import execute
from test_plane_oracle import data, network
from test_survey import Q, sample


def test_K18_03_two_more_archive_digests_before_review(monkeypatch):
    names = {"smartgis/survey_review.py", "core/sg_spec/plan_contract.py"}
    assert set(review.HASHES) == names
    items = {name: name.encode() for name in names}
    monkeypatch.setattr(review, "HASHES", {key: sha256(val).hexdigest() for key, val in items.items()})
    for name in names:
        with pytest.raises(ValueError, match="摘要"):
            review.prepare(lambda key, bad=name: items[key] + (b"!" if bad == key else b""))


def test_K18_03_preserve_boundary_order_and_all_components():
    result = execute("survey.fit", Q, [sample()]).result
    view, summary = review.inputs(result)
    assert summary == {
        "coordinate_space": "source_xy",
        "area_m2": 480000.0,
        "inside": 2,
        "boundary": 1,
        "outside": 1,
        "covered": 3,
        "max_outside_m": 100.0,
    }
    assert view["positions"] == ["inside", "boundary", "outside", "inside"]
    assert view["control_hull"] == result["hull"]
    assert view["residuals"] == [[row["deltaE"], row["deltaN"]] for row in result["rows"][4:]]


@pytest.mark.parametrize("groups", [37, 38, 125, 126])
def test_K18_03_check_review_subset_does_not_truncate_result(groups):
    rows = [
        [str(i) + "-" + key, role, *point]
        for i in range(groups)
        for key, role, *point in network(300 + i)
    ]
    result = execute("survey.fit", Q, [data(rows)]).result
    view, summary = review.inputs(result)
    assert len(view["controls"]) == min(300, 8 * groups)
    assert len(view["checks"]) == min(500, 4 * groups)
    assert len(result["rows"]) == groups * 12
    assert summary["covered"] + summary["outside"] == 4 * groups
    checks = [r for r in result["rows"] if r["role"] == "check"]
    if len(checks) > 500:
        checks = sorted(checks, key=lambda r: r["outsideM"], reverse=True)[:500]
    assert view["checks"] == [[r["east"], r["north"]] for r in checks]
    assert view["positions"] == [r["position"] for r in checks]
    assert view["residuals"] == [[r["deltaE"], r["deltaN"]] for r in checks]
