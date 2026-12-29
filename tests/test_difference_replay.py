"""Keep the archived conditions separate from adaptation of current parcel exports."""

import hashlib

import pytest
import replay_difference as diff
from sa_spec.models import Issue
from test_uncovered import dataset, inspect
from test_uncovered_requests import BLOCKED, GOALS


def test_K18_03_never_execute_changed_archive_inputs(monkeypatch):
    items = {name: name.encode() for name in diff.HASHES}
    assert len(items) == 2 and "tests/test_uncovered.py" in items
    monkeypatch.setattr(diff, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in items.items()})
    for bad in items:
        with pytest.raises(ValueError, match="摘要"):
            diff.prepare(lambda name, changed=bad: items[name] + (b"?" if changed == name else b""))


def test_K18_03_K01_05_difference_adapter_does_not_invent_an_export():
    parcels, sites = dataset()
    inputs = {"sites": sites.content.encode(), "parcels": parcels.content.encode()}
    params = {"radius": 10, "source": 4547, "epsg": 4547}
    with pytest.raises(ValueError):
        diff.analyze(inputs, params, export_uncovered=False)
    result, files = diff.analyze(inputs, params, export_uncovered=True)
    assert result["statistics"] == {
        "parcel_area_m2": 10000,
        "uncovered_m2": 8000,
        "uncovered_parcel_count": 1,
    }
    assert result["rows"][0][-1] == inspect(files["uncovered.gpkg"])[0][-1] == 8000


def test_K18_03_only_the_current_parser_decides_whether_a_phrase_is_supported():
    for text in GOALS:
        plan = diff.compile_plan(diff.Request(text=text))
        assert plan["values"]["radius"] == 10 and plan["values"]["export_uncovered"]
    for suffix in BLOCKED:
        with pytest.raises(Issue):
            diff.compile_plan(diff.Request(text="学校周边10米缓冲区，" + suffix))


@pytest.mark.parametrize(("side", "reason"), [("all", "所选地块均已覆盖"), ("west", "没有选中地块")])
def test_K18_03_an_empty_difference_has_two_distinct_causes(side, reason):
    from sa_tools.registry import execute
    from test_gis import Q

    reply = execute("gis.buffer", dict(Q, side=side, radius=60, export_uncovered=True), dataset())
    assert reply.result["uncoveredCount"] == 0
    assert bool(reply.result["rows"]) == (side == "all")
    assert any(reason in note and "空图层" in note for note in reply.notices)
