"""The recorded plane transformation must account for the signed residual of every point."""

import base64
import csv
import io
import math

import pytest
from sa_agent.work import Service
from sa_data import survey
from sa_tools.project import Project
from sa_tools.registry import execute
from test_lineage import run
from test_survey import Q, sample


def altered(monkeypatch, edit):
    original = survey.solve

    def replace(*args):
        fit, stats, rows, hull = original(*args)
        edit(fit, rows)
        return fit, stats, rows, hull

    monkeypatch.setattr(survey, "solve", replace)


@pytest.mark.parametrize("key", ["a", "b", "angle", "scale", "dh", "translationE", "translationN"])
@pytest.mark.parametrize("mode", ["tiny", "type", "missing", "nan"])
def test_K18_03_K02_04_recheck_round_trip_parameters_before_publication(monkeypatch, key, mode):
    def change(fit, rows):
        if mode == "missing":
            del fit[key]
        elif mode == "type":
            fit[key] = True
        elif mode == "tiny":
            fit[key] = math.nextafter(fit[key], math.inf)
        else:
            fit[key] = math.nan

    altered(monkeypatch, change)
    report = execute("survey.fit", Q, [sample(check_shift=5)])
    assert report.error == "survey_review" and not report.result


@pytest.mark.parametrize("key", ["sourceOrigin", "targetOrigin"])
@pytest.mark.parametrize("index", [0, 1])
def test_K18_03_plane_pivot_must_match_control_means(monkeypatch, key, index):
    def change(fit, rows):
        fit[key][index] += 1

    altered(monkeypatch, change)
    assert execute("survey.fit", Q, [sample()]).error == "survey_review"


@pytest.mark.parametrize("column", ["deltaE", "deltaN", "deltaH"])
def test_K18_03_signed_independent_residuals_are_not_just_lengths(monkeypatch, column):
    def change(fit, rows):
        for row in rows:
            row[column] = -row[column]

    altered(monkeypatch, change)
    doc = sample(check_shift=0.25)
    # Add independent source, target and vertical residuals without changing the control fit.
    data = list(csv.reader(io.StringIO(base64.b64decode(doc.content).decode())))
    data[5][-2] = str(float(data[5][-2]) + 1)
    data[5][-1] = str(float(data[5][-1]) + 1)
    doc.content = base64.b64encode(("\n".join(",".join(r) for r in data) + "\n").encode()).decode()
    assert execute("survey.fit", Q, [doc]).error == "survey_review"


def test_K18_03_K01_05_failed_transform_keeps_the_last_usable_map(monkeypatch, tmp_path):
    app = Service(Project(tmp_path / "核对.smartapp"))
    key = app.db.create()
    words = "求四参数，EPSG:4547，椭球高"
    prior = run(app, key, words, [sample()])["current"]
    altered(monkeypatch, lambda fit, rows: fit.update(translationN=fit["translationN"] + 1))
    blocked = run(app, key, words, [sample(check_shift=0.2)])
    assert blocked["current"] == prior and not blocked["entries"][-1].get("version")
    assert "核对" in blocked["entries"][-1]["answer"]
