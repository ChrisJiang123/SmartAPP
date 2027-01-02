"""A reconciled table can disagree with the map's area or side selection."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_gis import box, layer
from test_legacy_buffer_areas import blocked, earlier
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped, parcel


@pytest.mark.parametrize(
    "words,edit",
    [
        (NEAR, "json_set(result,'$.rows[0].area',10001,'$.area',10001)"),
        (NEAR, "json_set(result,'$.query.side','west')"),
        (NEAR, "json_set(result,'$.query.radius',700)"),
        (
            NEAR,
            "json_set(result,'$.rows',json('[]'),'$.count',0,'$.area',0,'$.parcels[0].hit',json('false'))",
        ),
        (BUFFER, "json_set(result,'$.query.side','east')"),
        (BUFFER, "json_set(result,'$.query.side','west')"),
        (
            BUFFER,
            "json_set(result,'$.rows[2].area',10001,'$.rows[2].remaining',10001,'$.area',30001,'$.remaining',json_extract(result,'$.remaining')+1)",
        ),
    ],
)
def test_K01_05_K07_06_K18_03_balance_alone_does_not_establish_selection(tmp_path, words, edit):
    app, key, _ = mapped(tmp_path / "原版筛选.smartapp", words)
    earlier(app, key, edit)
    blocked(app, key)


@pytest.mark.parametrize("words", [NEAR, BUFFER])
def test_K01_05_K07_06_K18_03_centre_on_divider_and_multiple_sites(tmp_path, words):
    # The only parcel is centred on the divider. Both reference points
    # lie inside it. Neither the zero distance nor the eastern tie is missing.
    app = Service(Project(tmp_path / "中心线.smartapp"))
    key = app.db.create()
    site = layer("水源", "Point", [[500010, 3300010], [500070, 3300070]])
    area = layer("地块", "Polygon", [box(500000)])
    first = run(app, key, words, [site, area])["current"]
    assert first["rows"][0]["distance"] == 0
    east = run(app, key, "只看东侧")["current"]
    west = run(app, key, "只看西侧")["current"]
    for n in (1, 2, 3):
        earlier(app, key, number=n)
    assert app.state(key, strict_result=True)["current"] == west and west["rows"] == []
    assert app.db.read(key, 2, review=True)["current"] == east
    assert east["rows"] == first["rows"]
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
    reply = parcel(app, key, parcel_id="0", version=2, measurement="distance")
    assert reply.result["segment"]["ties"] == 2 and reply.result["referenceFeature"] == 1
