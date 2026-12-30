"""Run comparison guards even on a machine without either archive."""

import hashlib

import pytest
import replay_survey_table as replay
from test_survey import survey_points


def test_K18_03_survey_table_only_loads_saved_readers(monkeypatch):
    paths = set(replay.HASHES)
    assert paths == {"smartgis/survey_points.py", "core/sg_data/formats.py", "smartgis/csv_reading.py"}
    blobs = {p: p.encode() for p in paths}
    monkeypatch.setattr(replay, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in blobs.items()})
    for changed in paths:
        with pytest.raises(ValueError, match="摘要"):
            replay.prepare(lambda path, bad=changed: blobs[path] + (b" " if path == bad else b""))


@pytest.mark.parametrize("index", range(8))
def test_K18_03_survey_comparison_detects_changed_roles_names_and_each_axis(index):
    raw = survey_points(legacy=True).encode()
    header, *rows = [line.split(",") for line in raw.decode().splitlines()]
    reference = [[key, role, *map(float, values)] for key, role, *values in rows]
    replay.compare(raw, header, reference)
    reference[-1][index] = (
        "control" if index == 1 else "007b" if index == 0 else reference[-1][index] + 1
    )
    with pytest.raises(AssertionError):
        replay.compare(raw, header, reference)


def test_K18_03_diagnose_original_line_and_column_without_echo():
    raw = survey_points(legacy=True).replace("001,control", "001,私有").encode()
    report = {"total": 1, "rows": [{"line": 3, "columns": [2]}]}
    replay.reject(raw, report)
    for field, value in [("line", 2), ("columns", [1])]:
        with pytest.raises(AssertionError):
            replay.reject(raw, {"total": 1, "rows": [{**report["rows"][0], field: value}]})
