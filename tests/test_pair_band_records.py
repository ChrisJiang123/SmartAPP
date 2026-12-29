"""Distinguish read calibration from defaults without recording private band names."""

import base64

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q
from test_grid_metadata import thermal
from test_lineage import run
from test_ndvi import scene


def period(index, *, label="private", skip=()):
    f = scene(labels=(label, "private_second"), calibration=((1, 0), (2, 3)), unit=("m", "K"))
    raw = base64.b64decode(f.content)
    for field in skip:
        before = ('role="' + field + '" sample="0"').encode()
        assert raw.count(before) == 1
        start = raw.rindex(b"<Item ", 0, raw.index(before))
        end = raw.index(b"</Item>", raw.index(before)) + len(b"</Item>")
        raw = raw[:start] + b" " * (end - start) + raw[end:]
    return f.model_copy(update={"name": f"{index}.tif", "content": base64.b64encode(raw).decode()})


@pytest.mark.parametrize("band,unit,scale,offset", [(1, "DN", 1, 0), (2, "K", 0.5, 3)])
def test_K18_03_per_period_metadata_is_independent(band, unit, scale, offset):
    files = [thermal(90), thermal(110)]
    for _ in range(2):
        report = execute("rs.check_pair", {"band": band}, files)
        meta = report.result["bandMetadata"]
        assert meta["descriptionMatch"] is True
        assert (
            meta["before"]
            == meta["after"]
            == {
                "band": band,
                "scale": scale,
                "offset": offset,
                "unit": unit,
                "descriptionPresent": True,
                "scaleSource": "file",
                "offsetSource": "file",
            }
        )
        meta["before"].clear()
        assert meta["after"]["band"] == band


def test_K18_03_absent_and_different_descriptions_are_distinct():
    for label, match in [(None, None), ("private_B", False), ("private", True)]:
        report = execute("rs.check_pair", {"band": 1}, [period(1), period(2, label=label)])
        meta = report.result["bandMetadata"]
        assert meta["descriptionMatch"] is match and meta["after"]["descriptionPresent"] is bool(label)
        assert ("描述不一致" in str(report.notices)) is (match is False)
        assert "private" not in str(report)


def test_K18_03_K07_03_defaults_are_identified_per_band_and_period(tmp_path):
    files = [period(1, skip=["scale"]), period(2, skip=["offset"])]
    report = execute("rs.check_pair", {"band": 1}, files)
    assert not report.error
    metadata = report.result["bandMetadata"]
    for key, left, right in [("scaleSource", "default", "file"), ("offsetSource", "file", "default")]:
        assert metadata["before"][key] == left and metadata["after"][key] == right
    assert "默认" in report.result["summary"]
    assert "默认" not in execute("rs.check_pair", {"band": 2}, files).result["summary"]
    root = tmp_path / "本地核查.smartapp"
    app = Service(Project(root))
    key = app.db.create()
    state = run(app, key, "核对两期影像，第1层", files)
    assert not state["current"] and state["pending"]
    assert state["entries"][-1]["answer"] == report.result["summary"]
    state = run(Service(Project(root)), key, "比较两期影像，第1波段，阈值5")
    assert state["current"]["version"] == 1
    for notes in [
        report.notices,
        execute("rs.change", Q, files).notices,
        state["entries"][0]["notices"],
        state["entries"][-1]["notices"],
    ]:
        assert any("前期" in n and "比例按 1" in n and "偏移" not in n for n in notes)
        assert any("后期" in n and "偏移按 0" in n and "比例" not in n for n in notes)
        assert "private" not in str(notes)
