"""Analytic rectangles and diagonal edge cases, after the archive distribution suite."""

import math

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_lineage import run
from test_survey import Q

CONTROL = [(0, 0), (100, 0), (100, 60), (0, 60)]
CHECK = [(10, 20), (30, 60), (103, 40), (-3, -4)]
GOALS = [
    "核对独立检查点是否在控制点凸包范围内",
    "检查点都在控制点凸包内吗",
    "看看哪些检查点在控制点凸包外",
]


def synthetic(controls=CONTROL, checks=CHECK, offsets=None):
    lines = ["id,role,e,n,h,ref_e,ref_n,ref_h"]
    for role, group in (("control", controls), ("check", checks)):
        for i, (e, n) in enumerate(group):
            e += 500000
            n += 3320000
            de, dn, dh = (offsets or {}).get(i, (0, 0, 0)) if role == "check" else (0, 0, 0)
            lines.append(f"{role}{i},{role},{e},{n},10,{e + 2 + de},{n - 4 + dn},{11 + dh}")
    return table("\r\n".join(lines))


def fit(**kwargs):
    out = execute("survey.fit", Q, [synthetic(**kwargs)])
    assert not out.error and not out.choice
    return out.result


@pytest.mark.parametrize("goal", GOALS)
def test_K07_03_K18_03_hull_goals_reuse_same_fit_with_traceable_followup(tmp_path, goal):
    path = tmp_path / "分布.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    one = run(app, key, goal, [synthetic()])
    assert one["entries"][-1]["choiceKind"] == "source_epsg"
    app = Service(Project(path))
    answer = run(app, key, "检查点误差，EPSG:4547，椭球高")
    summary = answer["entries"][-1]["answer"]
    assert all(word in summary for word in ("内部 1", "边界 1", "外部 2", "5 米", "全部 4"))
    assert "check2" in summary and "check3" in summary
    assert answer["current"]["fit"] == fit()["fit"]
    assert answer["current"]["origins"]["epsg"]["turn"] == 2
    direct = run(app, app.db.create(), goal + "，EPSG:4547，椭球高", [synthetic()])
    assert direct["entries"][-1]["answer"] == summary


def test_K18_03_source_hull_independent_of_reference_and_all_checks_used():
    base = fit()
    shifted = fit(offsets={0: (200, 0, 0), 3: (-3, -4, 2)})
    assert base["fit"] == shifted["fit"] and base["hull"] == shifted["hull"]
    for result in (base, shifted):
        stats = result["stats"]
        assert [stats[k] for k in ("hullArea", "inside", "boundary", "outside", "maxOutside")] == [
            6000,
            1,
            1,
            2,
            5,
        ]
        assert [r["outsideM"] for r in result["rows"][4:]] == [0, 0, 3, 5]
    assert shifted["stats"]["checkRmse"] == pytest.approx(math.sqrt((200**2 + 5**2) / 4))
    assert shifted["stats"]["checkHeight"] == pytest.approx(1)


def test_K18_03_diagonal_edge_no_snapping():
    result = fit(
        controls=[(0, 0), (100, 0), (0, 100)],
        checks=[(25, 75), (40, 59.999999), (60, 40.000001), (80, 80)],
    )
    rows = result["rows"][3:]
    assert [r["position"] for r in rows] == ["boundary", "inside", "outside", "outside"]
    assert rows[2]["outsideM"] == pytest.approx(1e-6 / math.sqrt(2), abs=1e-9)
    assert result["stats"]["maxOutside"] == pytest.approx(60 / math.sqrt(2))


def test_K18_03_final_corner_and_check_not_cut_off():
    controls = CONTROL[:3] + [(i % 30 + 1, i // 30 + 1) for i in range(297)] + CONTROL[3:]
    checks = [(i % 50 + 1, 30 + i // 50) for i in range(500)] + [(110, 30)]
    result = fit(controls=controls, checks=checks, offsets={500: (0.25, -0.5, 1)})
    assert [500000, 3320060] in result["hull"] and len(result["rows"]) == 802
    assert result["stats"]["hullArea"] == 6000 and result["stats"]["outside"] == 1
    last = result["rows"][-1]
    assert last["id"] == "check500" and last["position"] == "outside"
    assert [last["deltaE"], last["deltaN"]] == pytest.approx([-0.25, 0.5])


def test_K18_03_all_outside_independent_errors():
    result = fit(checks=[(-1, 20), (40, 61), (106, 20)], offsets={2: (3, 4, 2)})
    assert result["stats"]["outside"] == 3 and result["stats"]["maxOutside"] == 6
    assert result["stats"]["checkRmse"] == pytest.approx(5 / math.sqrt(3))


@pytest.mark.parametrize(
    "phrase",
    [
        "计算检查点凸包",
        "导出控制点凸包",
        "求控制点凸包和检查点凸包",
        "核对检查点并导出控制点凸包边界",
        "核对控制点凸包和检查点，另做影像差值",
        "检查点在控制点凸包内，评定合格",
        GOALS[0] + "并判定达标",
        GOALS[1] + "，导出检查点凸包",
    ],
)
def test_K07_03_K18_03_forbid_partial_hull_requests(phrase):
    with pytest.raises(Issue):
        parse(phrase, None, True)


def test_K18_03_K07_03_inside_and_outside_id_examples(tmp_path):
    app = Service(Project(tmp_path / "分布统计.smartapp"))

    def report(points):
        result = run(app, app.db.create(), GOALS[2] + "，EPSG:4547，椭球高", [synthetic(checks=points)])
        return result["entries"][-1]["answer"]

    inside = report([(10, 10), (20, 20), (30, 10)])
    assert "外部 0" in inside and "check" not in inside
    many = report([(101 + i, 10 + (i % 2)) for i in range(12)])
    assert "外部 12" in many and "全部 12" in many and "check0" in many and "check11" not in many
    assert "前" in many
