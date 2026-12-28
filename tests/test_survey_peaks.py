"""Compare archived independent-check maxima with the original residual data."""

import base64

import pytest
from sa_tools.registry import execute
from test_helmert import Q as spatial
from test_helmert import sample as spatial_sample
from test_survey import Q, sample, survey_points
from test_survey_review import corrupt


def test_K18_03_signed_height_and_horizontal_check_maxima():
    raw = sample()
    rows = survey_points().splitlines()
    for i, index, delta in ((5, 5, -0.120), (5, 6, 0.05), (7, 7, 0.24)):
        row = rows[i].split(",")
        row[index] = str(float(row[index]) + delta)
        rows[i] = ",".join(row)
    raw.content = base64.b64encode("\n".join(rows).encode()).decode()
    result = execute("survey.fit", Q, [raw]).result
    assert result["stats"]["maxCheckHorizontal"] == pytest.approx(0.13, abs=1e-9)
    assert result["stats"]["maxCheckHeight"] == pytest.approx(0.24, abs=1e-9)
    assert result["rows"][6]["deltaH"] < 0
    assert result["rows"][4]["horizontal"] == result["stats"]["maxCheckHorizontal"]


@pytest.mark.parametrize(
    "command,q,doc", [("survey.fit", Q, sample()), ("survey.helmert", spatial, spatial_sample())]
)
def test_K02_04_preserve_units_of_check_maxima(command, q, doc):
    result = execute(command, q, [doc]).result
    checks = [r for r in result["rows"] if r["role"] == "check"]
    stats = result["stats"]
    assert stats["maxCheckHorizontal"] == max(r["horizontal"] for r in checks)
    assert stats["maxCheckHeight"] == max(abs(r["deltaH"]) for r in checks)
    if command == "survey.helmert":
        assert stats["maxCheckSpatial"] == max(r["spatial"] for r in checks)
    else:
        assert "maxCheckSpatial" not in stats


@pytest.mark.parametrize(
    "change",
    [
        lambda s, r, h: r[4].pop("horizontal"),
        lambda s, r, h: r[1].update(deltaE=None),
        lambda s, r, h: r[3].update(deltaN=True),
        lambda s, r, h: r[6].update(deltaH=float("inf")),
        lambda s, r, h: r[5].update(horizontal=-1.0),
        lambda s, r, h: r[5].update(deltaN=r[5]["deltaN"] + 1.0),
        lambda s, r, h: s.update(checkHeight=13.0),
        lambda s, r, h: s.update(controlRmse=-1.0),
        lambda s, r, h: s.update(maxCheckHorizontal=1.0),
        lambda s, r, h: s.update(maxCheckHeight=True),
    ],
)
def test_K18_03_inconsistent_residual_statistics_are_not_saved(monkeypatch, change):
    corrupt(monkeypatch, change)
    reply = execute("survey.fit", Q, [sample(check_shift=0.03)])
    assert reply.error == "survey_review" and not reply.result


@pytest.mark.parametrize(
    "change",
    [
        lambda s, r, h: r[6].update(spatial=-r[6]["spatial"] - 1),
        lambda s, r, h: r[0].pop("spatial"),
        lambda s, r, h: s.update(maxCheckSpatial=float("nan")),
        lambda s, r, h: s.update(checkSpatial=5.0),
    ],
)
def test_K18_03_inconsistent_geocentric_length_or_statistics(monkeypatch, change):
    corrupt(monkeypatch, change)
    reply = execute("survey.helmert", spatial, [spatial_sample()])
    assert reply.error == "survey_review" and not reply.result


def test_K18_03_exact_archived_complex_magnitude():
    import numpy as np

    rows = survey_points().splitlines()
    for i in range(5, len(rows)):
        row = rows[i].split(",")
        row[5] = str(float(row[5]) + i * 0.0124321)
        row[6] = str(float(row[6]) - i * 0.09321)
        rows[i] = ",".join(row)
    f = sample()
    f.content = base64.b64encode("\n".join(rows).encode()).decode()
    result = execute("survey.fit", Q, [f]).result
    residuals = np.array(
        [complex(r["deltaE"], r["deltaN"]) for r in result["rows"] if r["role"] == "check"]
    )
    horizontal = np.abs(residuals)
    assert result["stats"]["maxCheckHorizontal"] == float(max(horizontal))
    assert result["stats"]["checkRmse"] == float(np.sqrt(np.mean(horizontal**2)))
