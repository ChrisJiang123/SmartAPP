"""An early title change persisted the default value of named_pair."""

from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_ndvi import scene


def early_title(folder, *, value="false", modern=False):
    app = Service(Project(folder / "SmartApp.smartapp"))
    key = app.db.create()
    run(app, key, "计算 NDVI", [scene()])
    data = app.db.raster(key, 1)
    run(app, key, "把标题改成植被指数")
    with closing(app.db.connect()) as db, db:
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,'$[0].layerStamp','$[1].layerStamp',"
            "'$[0].resultStamp','$[1].resultStamp') WHERE id=?",
            (key,),
        )
        if not modern:
            db.execute(
                "UPDATE versions SET result=json_remove(result,'$.origins','$.bandSources',"
                "'$.readback','$.validity','$.pixelReport') WHERE chat=?",
                (key,),
            )
        db.execute(
            "UPDATE versions SET result=json_set(result,'$.query.named_pair',json(?)) WHERE chat=? AND num=2",
            (value, key),
        )
    return app, key, data


def test_K01_05_K07_06_K18_03_old_index_title_keeps_the_same_image(tmp_path):
    app, key, data = early_title(tmp_path)
    assert app.db.raster(key, 2) == data
    ref = ProjectRef(app.db.path, key)
    chain = ref.trace(2)
    assert [row["command"] for row in chain] == ["rs.ndvi", "map.rename"]
    assert "named_pair" not in chain[0]["params"]
    assert chain[1]["params"]["named_pair"] is False
    assert chain[1]["params"]["title"] == "植被指数"
    assert not execute("project.audit", {}, [], workspace=ref).error


@pytest.mark.parametrize("value", ["true", "null", "0", "1", '"false"', "[]", "{}"])
def test_K01_05_K07_06_K18_03_reject_values_other_than_boolean_false(tmp_path, value):
    app, key, data = early_title(tmp_path, value=value)
    with pytest.raises(Issue, match="integrity"):
        app.db.raster(key, 2)
    assert app.db.raster(key, 1) == data


def test_K01_05_K07_06_K18_03_newer_layout_must_not_gain_a_parameter(tmp_path):
    app, key, _ = early_title(tmp_path, modern=True)
    assert execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error == "integrity"
