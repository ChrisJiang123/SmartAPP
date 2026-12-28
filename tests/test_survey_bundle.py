"""Replay the recorded plane fit and check the three archived result file contracts."""

import base64
import csv
import hashlib
import io
import json
import sqlite3
import zipfile

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_cli import invoke
from test_lineage import run
from test_survey import sample, survey_points


def session(root):
    app = Service(Project(root))
    k = app.db.create()
    f = sample()
    raw = survey_points(check_shift=0.03).replace("005,check", "=5,check")
    f.content = base64.b64encode(raw.encode()).decode()
    first = run(app, k, "求四参数，EPSG:4547，椭球高", [f])["current"]
    assert first
    return app, k, first


def unpack(content):
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        assert sorted(z.namelist()) == ["check_distribution.csv", "residuals.csv", "transform.json"]
        assert z.testzip() is None

        def read(name):
            return list(csv.DictReader(io.StringIO(z.read(name).decode("utf-8-sig"))))

        return (
            json.loads(z.read("transform.json")),
            read("residuals.csv"),
            read("check_distribution.csv"),
        )


@pytest.mark.parametrize("words", ["导出检查点成果包", "把四参数结果打包", "下载第1版的测绘检查包"])
def test_K18_03_K01_05_checked_survey_archive(tmp_path, words):
    root = tmp_path / "项目.smartapp"
    app, k, first = session(root)
    state = run(app, k, words)
    assert state["current"] == first
    entry = state["entries"][-1]
    assert "archive" not in entry and entry["surveyBundle"]["version"] == 1
    info = entry["surveyBundle"]
    app = Service(Project(root))
    report = execute("survey.archive", {"version": 1}, [], workspace=ProjectRef(app.db.path, k))
    assert report.outcome == "unchanged"
    data = base64.b64decode(report.result["archive"], validate=True)
    assert hashlib.sha256(data).hexdigest() == info["sha256"] == report.result["sha256"]
    transform, residuals, positions = unpack(data)
    assert transform["source_origin_xy"] == first["fit"]["sourceOrigin"]
    assert transform["reference_origin_xy"] == first["fit"]["targetOrigin"]
    assert transform["angle_degrees"] == first["fit"]["angle"]
    assert transform["epsg"] == 4547 and transform["datum"] == "椭球高"
    assert transform["controls"] == transform["checks"] == len(residuals) == len(positions) == 4
    assert (
        [p["check_id"] for p in residuals]
        == [p["check_id"] for p in positions]
        == ["004", "'=5", "006", "007"]
    )
    assert positions[2] == {"check_id": "006", "position": "outside", "outside_m": "100.0"}
    for row, source in zip(residuals, first["rows"][4:], strict=True):
        for key, field in (
            ("dx_m", "deltaE"),
            ("dy_m", "deltaN"),
            ("dz_m", "deltaH"),
            ("radial_m", "horizontal"),
        ):
            assert float(row[key]) == source[field]
    assert run(app, k, "撤销")["current"] is None
    assert run(app, k, "重做")["current"] == first


def test_K03_06_archive_specific_revision_and_cli(tmp_path):
    root = tmp_path / "测区.smartapp"
    app, k, first = session(root)
    assert first["version"] == 1
    second = run(app, k, "把标题改成测区")["current"]
    state = run(app, k, "导出第1版检查点成果包")
    assert state["current"] == second and state["entries"][-1]["surveyBundle"]["version"] == 1
    code, out = invoke("survey.archive", "--project", str(root), "--chat", k, "--params", "{}")
    assert code == 0 and out["results"][0]["result"]["version"] == 2
    assert out["results"][0]["result"]["sha256"] == state["entries"][-1]["surveyBundle"]["sha256"]
    assert app.state(k) == state


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE inputs SET files='[]'",
        "UPDATE versions SET result=json_set(result,'$.rows[4].deltaH',123)",
        "UPDATE versions SET result=json_set(result,'$.fit.a',2.0)",
    ],
)
def test_K01_05_refuse_changed_input_or_result(tmp_path, sql):
    app, k, _ = session(tmp_path / "测区.smartapp")
    with sqlite3.connect(app.db.path) as db:
        db.execute(sql)
    report = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, k))
    assert report.error == "integrity" and not report.result


def test_K03_05_api_requires_version_dialog_digest_and_correct_project(tmp_path):
    from fastapi.testclient import TestClient
    from sa_server.api import create_app

    api = create_app(tmp_path, "http://testserver", "unit")
    s = api.state.service
    k = s.db.create()
    run(s, k, "求四参数，EPSG:4547，椭球高", [sample()])
    bundle = run(s, k, "下载四参数结果")["entries"][-1]["surveyBundle"]
    link = f"/api/chats/{k}/version/1/survey"
    auth = {"authorization": "Bearer unit"}
    args = {"sha256": bundle["sha256"]}
    with TestClient(api) as c:
        assert c.get(link, params=args).status_code == 403
        assert c.get(link.replace(k, s.db.create()), headers=auth, params=args).status_code == 404
        assert c.get(link, headers=auth, params={"sha256": "0" * 64}).status_code == 409
        response = c.get(link, headers=auth, params=args)
        assert response.headers["content-type"] == "application/zip"
        assert len(unpack(response.content)[1]) == 4
        assert hashlib.sha256(response.content).hexdigest() == args["sha256"]


def test_K01_05_previous_plane_fit_lengths_keep_exact_original_values(tmp_path):
    import numpy as np

    app, k, first = session(tmp_path / "测量.smartapp")
    with sqlite3.connect(app.db.path) as db:
        record = json.loads(db.execute("SELECT result FROM versions WHERE num=1").fetchone()[0])
        rows = record["rows"]
        distance = np.hypot([r["deltaE"] for r in rows], [r["deltaN"] for r in rows])
        for v, r in zip(distance, rows, strict=True):
            r["horizontal"] = float(v)
        stats = record["stats"]
        for key in ("maxCheckHorizontal", "maxCheckHeight"):
            stats.pop(key)
        stats["controlRmse"] = float(np.sqrt(np.mean(distance[:4] ** 2)))
        stats["checkRmse"] = float(np.sqrt(np.mean(distance[4:] ** 2)))
        db.execute("UPDATE versions SET result=? WHERE num=1", (json.dumps(record),))
    report = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, k))
    assert report.outcome == "unchanged"
    _, table, _ = unpack(base64.b64decode(report.result["archive"]))
    assert [float(r["radial_m"]) for r in table] == list(distance[4:])
    assert app.state(k)["current"]["version"] == first["version"]
