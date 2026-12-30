"""A saved padded role can be replayed only in a historical archive request."""

import base64
import sqlite3

import pytest
from sa_agent.work import Service
from sa_data import survey
from sa_spec.models import File
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_lineage import run
from test_pair_role_fields import wrong_role
from test_survey import Q
from test_survey_bundle import unpack


def previous(tmp_path, monkeypatch):
    source = wrong_role(" control ")
    original = survey.survey_record
    app = Service(Project(tmp_path / "旧记录.smartapp"))
    key = app.db.create()
    # A previous SmartApp release stripped surrounding whitespace on all fields.
    with monkeypatch.context() as m:
        m.setattr(survey, "survey_record", lambda *args: [item.strip() for item in original(*args)])
        state = run(app, key, "求四参数，EPSG:4547，椭球高", [source])
        assert state["current"]["stats"]["controls"] == 4
        receipt = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, key))
        assert not receipt.error
    with sqlite3.connect(app.db.path) as db:
        db.execute("UPDATE versions SET result=json_remove(result,'$.roleFormat') WHERE num=1")
    return ProjectRef(app.db.path, key), source, receipt.result


def test_K01_05_K18_03_padded_role_can_only_replay_previous_version(tmp_path, monkeypatch):
    ref, file, expected = previous(tmp_path, monkeypatch)
    for _ in range(2):
        response = execute("survey.archive", {}, [], workspace=ref)
        assert response.result == expected
        assert any("旧版" in msg and "空格" in msg for msg in response.notices)
        assert unpack(base64.b64decode(response.result["archive"]))[0]["checks"] == 4
    assert execute("survey.fit", Q, [file]).error == "survey_rows"
    assert execute("survey.fit", {**Q, "roleFormat": "legacy"}, [file]).error
    with pytest.raises(ValueError):
        File.model_validate({**file.model_dump(), "roleFormat": "legacy"})


@pytest.mark.parametrize(
    "field,value", [("$.roleFormat", "exact"), ("$.roleFormat", "other"), ("$.rows[1].role", "check")]
)
def test_K01_05_reject_inconsistent_saved_roles(tmp_path, monkeypatch, field, value):
    ref, _, _ = previous(tmp_path, monkeypatch)
    with sqlite3.connect(ref.path) as db:
        db.execute("UPDATE versions SET result=json_set(result,?,?) WHERE num=1", (field, value))
    response = execute("survey.archive", {}, [], workspace=ref)
    assert response.error == "integrity" and not response.result
