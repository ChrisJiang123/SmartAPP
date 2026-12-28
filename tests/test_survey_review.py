"""Rebuild the footprint independently of the fit, using all original pairs."""

import base64

import pytest
from sa_agent.work import Service
from sa_data import survey
from sa_tools.project import Project
from sa_tools.registry import execute
from test_helmert import Q as spatial
from test_helmert import sample as spatial_sample
from test_lineage import run
from test_survey import Q, sample, survey_points


@pytest.mark.parametrize(
    "method,query,source,area,distance",
    [
        ("survey.fit", Q, sample(), 480000, 100),
        ("survey.helmert", spatial, spatial_sample(), 9450000000, 20000),
    ],
)
def test_K02_04_K18_03_control_area_and_independent_positions(method, query, source, area, distance):
    reply = execute(method, query, [source])
    stats = reply.result["stats"]
    assert stats["hullArea"] == area
    assert (stats["inside"], stats["boundary"], stats["outside"]) == (2, 1, 1)
    assert stats["maxOutside"] == distance
    assert stats["checks"] == sum(stats[k] for k in ("inside", "boundary", "outside"))
    assert any("已逐点核对" in note for note in reply.notices)


def test_K18_03_review_permuted_original_rows():
    rows = survey_points().splitlines()
    doc = sample()
    doc.content = base64.b64encode(
        "\n".join(rows[i] for i in [0, 5, 1, 2, 8, 3, 6, 7, 4]).encode()
    ).decode()
    reply = execute("survey.fit", Q, [doc])
    assert [r["id"] for r in reply.result["rows"]] == [
        "000",
        "001",
        "002",
        "003",
        "004",
        "007",
        "005",
        "006",
    ]
    assert reply.result["stats"]["inside"] == 2


def corrupt(monkeypatch, change):
    original = survey.solve

    def changed(*args):
        fit, stats, rows, hull = original(*args)
        change(stats, rows, hull)
        return fit, stats, rows, hull

    monkeypatch.setattr(survey, "solve", changed)


def swap(stats, rows, hull):
    rows[4]["position"], rows[6]["position"] = rows[6]["position"], rows[4]["position"]
    rows[4]["outsideM"], rows[6]["outsideM"] = rows[6]["outsideM"], rows[4]["outsideM"]


@pytest.mark.parametrize(
    "change",
    [
        swap,
        lambda s, r, h: r[4].update(role="control"),
        lambda s, r, h: r[5].update(north=r[5]["north"] + 1),
        lambda s, r, h: r[0].update(outsideM=1),
        lambda s, r, h: r[6].update(outsideM=float("nan")),
        lambda s, r, h: r[5].update(id=r[4]["id"]),
        lambda s, r, h: r[4].pop("position"),
        lambda s, r, h: r.pop(),
        lambda s, r, h: s.update(controls=3, checks=5),
        lambda s, r, h: s.update(outside=True),
        lambda s, r, h: s.update(maxOutside=0),
        lambda s, r, h: h.pop(),
        lambda s, r, h: h[1].__setitem__(0, h[1][0] + 1),
    ],
)
@pytest.mark.parametrize(
    "method,query,source", [("survey.fit", Q, sample()), ("survey.helmert", spatial, spatial_sample())]
)
def test_K18_03_reject_inconsistent_scope_before_saving(monkeypatch, method, query, source, change):
    corrupt(monkeypatch, change)
    reply = execute(method, query, [source])
    assert reply.error == "survey_review" and not reply.result


def test_K07_03_keep_previous_after_failed_row_review(tmp_path, monkeypatch):
    svc = Service(Project(tmp_path / "检查点.smartapp"))
    k = svc.db.create()
    words = "求四参数，EPSG:4547，椭球高"
    prior = run(svc, k, words, [sample()])["current"]
    assert prior["stats"]["hullArea"] == 480000
    corrupt(monkeypatch, swap)
    state = run(svc, k, words, [sample(check_shift=0.1)])
    assert state["current"] == prior and len(svc.db.lineage(k, 1)) == 1
    assert "逐点核对" in state["entries"][-1]["answer"]
