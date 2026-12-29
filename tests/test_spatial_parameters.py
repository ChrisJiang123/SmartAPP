"""Reproject from source ENH. Reported geocentric and projected values must agree."""

import math

import numpy as np
import pytest
from sa_data import survey
from sa_tools.registry import execute
from test_helmert import Q, sample

VARIANTS = ["position_vector", "coordinate_frame", "translation_scale"]


def alter(monkeypatch, edit):
    original = survey.solve

    def corrupt(*args):
        result = original(*args)
        edit(*result[:3])
        return result

    monkeypatch.setattr(survey, "solve", corrupt)


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize(
    "key",
    ["translationX", "translationY", "translationZ", "scalePpm", "rotationX", "rotationY", "rotationZ"],
)
def test_K02_04_K18_03_verify_geocentric_coefficients_and_rotation_signs(monkeypatch, key, variant):
    def update(fit, stats, rows):
        if key.startswith("rotation"):
            fit[key] = -fit.get(key, 1.0)
        else:
            fit[key] = math.nextafter(fit[key], math.inf)

    alter(monkeypatch, update)
    report = execute("survey.helmert", Q | {"variant": variant}, [sample(variant, 0.2)])
    assert report.error == "survey_review" and not report.result


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize(
    "key", ["deltaE", "deltaN", "deltaH", "spatial", "spacePosition", "spaceOutside"]
)
def test_K18_03_geocentric_check_positions_and_signs(monkeypatch, key, variant):
    def update(fit, stats, rows):
        if key == "spaceOutside":
            stats[key] = None
        elif key == "spacePosition":
            rows[-1][key] = "inside"
        elif key == "spatial":
            # Preserve the aggregate consistency to simulate a row-level mismatch.
            for row in rows[-4:]:
                row[key] = 2.0
            stats["checkSpatial"] = stats["maxCheckSpatial"] = 2.0
        else:
            index = max(range(len(rows)), key=lambda i: abs(rows[i][key]))
            assert rows[index][key] != 0
            rows[index][key] *= -1

    alter(monkeypatch, update)
    report = execute("survey.helmert", Q | {"variant": variant}, [sample(variant, 0.2)])
    assert report.error == "survey_review" and not report.result


@pytest.mark.parametrize("variant", VARIANTS)
def test_K18_03_project_predictions_again_on_original_pairs(monkeypatch, variant):
    first = survey.helmert.fit_geocentric

    def changed(*args):
        fit, predicted = first(*args)
        predicted[-1] += np.array([0.3, 0.2, 0.1])
        return fit, predicted

    monkeypatch.setattr(survey.helmert, "fit_geocentric", changed)
    report = execute("survey.helmert", Q | {"variant": variant}, [sample(variant)])
    assert report.error == "survey_review" and not report.result


@pytest.mark.parametrize("variant", VARIANTS)
def test_K18_03_check_both_reported_rotation_conventions_and_unrotated_fit(variant):
    report = execute("survey.helmert", Q | {"variant": variant}, [sample(variant, 0.2)])
    assert not report.error and any("逐点复核地心" in n for n in report.notices)
