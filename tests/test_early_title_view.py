"""The live map, project check and file should agree about old title changes."""

from contextlib import closing

import pytest
from sa_spec.models import Issue
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_early_index_title import early_title


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.query.named_pair',json('true'))",
        "json_set(result,'$.query.named_pair',0)",
        "json_set(result,'$.query.extra',json('false'))",
        "json_set(result,'$.origin','wavelength')",
        "json_set(result,'$.query.red_band',1)",
    ],
)
def test_K01_05_K07_06_K18_03_old_title_does_not_authorize_other_changes(tmp_path, edit):
    app, key, data = early_title(tmp_path)
    assert app.state(key, strict_result=True)["current"]["query"]["title"] == "植被指数"
    with closing(app.db.connect()) as db, db:
        db.execute("UPDATE versions SET result=" + edit + " WHERE chat=? AND num=2", (key,))
        snapshot = db.execute("SELECT result FROM versions WHERE chat=? AND num=2", (key,)).fetchone()[0]
    view = app.state(key, strict_result=True)
    assert view["current"] == {"version": 2, "parent": 1, "unavailable": True}
    assert "撤销" in view["viewWarning"]
    assert execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error == "integrity"
    with pytest.raises(Issue, match="integrity"):
        app.db.raster(key, 2)
    assert app.db.raster(key, 1) == data
    with closing(app.db.connect()) as db:
        assert (
            db.execute("SELECT result FROM versions WHERE chat=? AND num=2", (key,)).fetchone()[0]
            == snapshot
        )
