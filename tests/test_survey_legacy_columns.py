"""Older survey maps may predate result receipts, but rows still need to align."""

from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_helmert import sample as spatial_sample
from test_lineage import run
from test_project_audit import check
from test_survey import sample


def old_survey(path, spatial, edit="result"):
    app = Service(Project(path))
    key = app.db.create()
    words = (
        "拟合布尔沙七参数，位置矢量法，源EPSG:4547，参考EPSG:32650，椭球高"
        if spatial
        else "求四参数，EPSG:4547，椭球高"
    )
    first = run(app, key, words, [spatial_sample() if spatial else sample()])["current"]
    assert first and first["analysis"] == "survey"
    # Keep the original bytes and all fields outside the specific old column.
    with closing(app.db.connect()) as db, db:
        db.execute("UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp') WHERE id=?", (key,))
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=?", (key,))
    return app, key, first


@pytest.mark.parametrize(
    ("spatial", "edit"),
    [
        (False, "json_set(result,'$.rows[0].spacePosition','control')"),
        (False, "json_set(result,'$.stats.spaceOutside',0)"),
        (False, "json_set(result,'$.rows[0].spatial',0)"),
        (True, "json_remove(result,'$.rows[0].spacePosition')"),
        (True, "json_remove(result,'$.stats.spaceOutside')"),
        (True, "json_remove(result,'$.rows[1].spatial')"),
        (True, "json_set(result,'$.rows[0].spacePosition',null)"),
        (True, "json_set(result,'$.rows[0].spacePosition','extra')"),
        (True, "json_set(result,'$.rows[0].spatial',null)"),
    ],
)
def test_K01_05_K07_06_K18_03_misaligned_columns_not_reused(tmp_path, spatial, edit):
    path = tmp_path / "早期点表.smartapp"
    app, key, _ = old_survey(path, spatial, edit)
    current = app.state(key, strict_result=True)
    assert current["current"] == {"version": 1, "parent": 0, "unavailable": True}
    assert current["before"] is None and "撤销" in current["viewWarning"]
    assert check(app, key).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        app.db.read(key, 1, review=True)
    assert Service(Project(path)).state(key, strict_result=True)["current"] == current["current"]


@pytest.mark.parametrize("spatial", [False, True])
def test_K01_05_K11_03_K18_03_aligned_legacy_columns_remain_readable(tmp_path, spatial):
    app, key, first = old_survey(tmp_path / "原点表.smartapp", spatial)
    assert app.state(key, strict_result=True)["current"] == first
    assert app.db.read(key, 1, review=True)["current"] == first
    assert not check(app, key).error


def test_K01_05_K18_03_spatial_table_before_hull_classification(tmp_path):
    # The independent sample contains four control and four check points.
    edit = (
        "json_remove(result,'$.stats.spaceOutside',"
        + ",".join(f"'$.rows[{i}].spacePosition'" for i in range(8))
        + ")"
    )
    app, key, _ = old_survey(tmp_path / "早期三维点.smartapp", True, edit)
    current = app.state(key, strict_result=True)["current"]
    assert len(current["rows"]) == 8 and all("spatial" in r for r in current["rows"])
    assert not any("spacePosition" in r for r in current["rows"])
    assert not check(app, key).error
