"""A distance hit can be a tangency. Positive buffer coverage cannot."""

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_legacy_buffer_areas import blocked, earlier
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped, parcel


@pytest.mark.parametrize(
    ("words", "edit"),
    [
        (BUFFER, "json_set(result,'$.rows[1].id','0')"),
        (BUFFER, "json_set(result,'$.rows[2].id','404')"),
        (BUFFER, "json_set(result,'$.parcels[0].hit',json('false'))"),
        (BUFFER, "json_set(result,'$.parcels[2].hit',json('true'))"),
        (BUFFER, "json_set(result,'$.count',3)"),
        (BUFFER, "json_set(result,'$.query.side','here')"),
        (BUFFER, "json_remove(result,'$.parcels[1].coverage')"),
        (BUFFER, "json_set(result,'$.parcels[2].coverage',json('{}'))"),
        (BUFFER, "json_set(result,'$.parcels[0].coverage',null)"),
        (BUFFER, 'json_set(result,\'$.parcels[#]\',json(\'{"id":"extra","hit":false}\'))'),
        (NEAR, "json_set(result,'$.rows[0].distance',501)"),
        (NEAR, "json_set(result,'$.rows[0].distance',-1)"),
        (NEAR, "json_set(result,'$.rows[0].id','1')"),
        (NEAR, "json_set(result,'$.parcels[1].id','0')"),
        (NEAR, "json_set(result,'$.parcels[0].hit',1)"),
        (NEAR, "json_set(result,'$.rows[0].id',0)"),
        (NEAR, "json_set(result,'$.rows[0].area',-1)"),
        (NEAR, "json_set(result,'$.area',10001)"),
        (NEAR, "json_set(result,'$.count',json('true'))"),
        (NEAR, "json_set(result,'$.query.radius',499)"),
        (NEAR, "json_set(result,'$.rows[0].covered',2)"),
        (NEAR, "json_remove(result,'$.parcels')"),
    ],
)
def test_K01_05_K07_06_K18_03_reject_inconsistent_map_and_ledger(tmp_path, words, edit):
    app, key, _ = mapped(tmp_path / "不符.smartapp", words)
    earlier(app, key, edit)
    blocked(app, key)


@pytest.mark.parametrize(
    ("words", "side", "rows", "hits"),
    [
        (NEAR, None, ["0"], 1),
        (NEAR, "只看西侧", [], 0),
        ("半径500米缓冲区", None, ["0", "1", "2"], 0),
        (BUFFER, None, ["0", "1", "2"], 2),
        (BUFFER, "只看东侧", ["0", "1"], 2),
        (BUFFER, "只看西侧", ["2"], 0),
    ],
)
def test_K01_05_K07_06_K18_03_keep_original_side_and_boundary_rules(tmp_path, words, side, rows, hits):
    app, key, first = mapped(tmp_path / "边界.smartapp", words)
    earlier(app, key)
    current = first
    if side:
        current = run(app, key, side)["current"]
        earlier(app, key, number=2)
    assert [row["id"] for row in current["rows"]] == rows and current["count"] == hits
    assert app.state(key, strict_result=True)["current"] == current
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
    for shape in current["parcels"]:
        reply = parcel(app, key, parcel_id=shape["id"])
        assert not reply.error and reply.result["hit"] is shape["hit"]
        assert ("row" in reply.result) == (shape["id"] in rows)
