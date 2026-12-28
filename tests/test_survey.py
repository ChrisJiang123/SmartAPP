"""Independent plane similarity solution and input checks."""

import base64
import json
import math

import numpy as np
import pytest
from sa_agent.work import Service
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_cli import invoke
from test_service import ready

Q = {"epsg": 4547, "datum": "椭球高"}


def survey_points(*, legacy=False, check_shift=0, reverse=False):
    coordinates = [(0, 0), (800, 0), (800, 600), (0, 600), (160, 190), (400, 0), (900, 450), (250, 300)]
    header = "id,role,x,y,z,ref_x,ref_y,ref_z" if legacy else "id,role,e,n,h,ref_e,ref_n,ref_h"
    lines = [header]
    for i, (e, n) in enumerate(coordinates):
        check = i >= 4
        h = 40 + i
        east = 500000 + e
        north = 3320000 + n
        ee = 500001.2 + e * 1.00001 - n * 0.0002 + (check_shift if check else 0)
        nn = 3319998.5 + e * 0.0002 + n * 1.00001
        if reverse:
            east, north = north, east
            ee, nn = nn, ee
        lines.append(
            f"{i:03d},{'check' if check else 'control'},{east},{north},{h},{ee},{nn},{h + 0.45}"
        )
    return "\n".join(lines) + "\n"


def sample(**kwargs):
    return File(name="控制点.csv", content=base64.b64encode(survey_points(**kwargs).encode()).decode())


def test_K02_04_SUR_W05_fit_independent_of_check_points():
    raw = sample(check_shift=0.03)
    item = execute("survey.fit", Q, [raw])
    assert not item.error and item.outcome == "changed"
    result = item.result
    assert result["analysis"] == "survey"
    fit = result["fit"]
    assert fit == execute("survey.fit", Q, [sample(check_shift=50)]).result["fit"]
    # Independent 2N x 4 planar least squares, with local origins.
    design = []
    ref = []
    for line in survey_points().splitlines()[1:5]:
        e, n, _, ee, nn, _ = map(float, line.split(",")[2:])
        x, y = e - 500000, n - 3320000
        design.extend([[1, 0, x, -y], [0, 1, y, x]])
        ref.extend([ee - 500000, nn - 3320000])
    de, dn, a, b = np.linalg.lstsq(design, ref, rcond=None)[0]
    assert fit["translationE"] == pytest.approx(500000 + de - 500000 * a + 3320000 * b, rel=1e-9)
    assert fit["translationN"] == pytest.approx(3320000 + dn - 500000 * b - 3320000 * a, rel=1e-9)
    assert fit["a"] == pytest.approx(a, rel=1e-9)
    assert fit["b"] == pytest.approx(b, rel=1e-9)
    assert fit["scale"] == pytest.approx(math.hypot(a, b), rel=1e-9)
    assert fit["angle"] == pytest.approx(math.degrees(math.atan2(b, a)), rel=1e-9)
    assert fit["dh"] == pytest.approx(0.45, rel=1e-9)
    assert result["stats"]["checkRmse"] == pytest.approx(0.03, abs=1e-9)
    assert result["stats"]["controlRmse"] < 1e-9
    assert result["stats"]["outside"] == 1
    rows = result["rows"]
    assert rows[5]["position"] == "boundary" and rows[6]["outsideM"] == 100
    assert rows[4]["deltaE"] == pytest.approx(-0.03, abs=1e-9) and rows[4]["id"] == "004"
    assert any("外推" in n for n in item.notices)


@pytest.mark.parametrize("text", ["拟合平面四参数", "求四参数", "四参数解算"])
def test_K07_03_survey_ask_three_steps(tmp_path, text):
    folder = tmp_path / "测区.smartapp"
    app = Service(Project(folder))
    k = app.db.create()
    app.submit(k, text, [sample(legacy=True, reverse=True)])
    assert ready(app, k)["entries"][-1]["choiceKind"] == "xy_order"
    app.submit(k, "NE", [])
    assert ready(app, k)["entries"][-1]["choiceKind"] == "source_epsg"
    app.submit(k, "EPSG:4547", [])
    assert ready(app, k)["entries"][-1]["choiceKind"] == "height_datum"
    app = Service(Project(folder))
    app.submit(k, "椭球高", [])
    state = ready(app, k)
    assert state["current"]["query"]["datum"] == "椭球高"
    assert state["current"]["query"]["epsg"] == 4547 and not state["pending"]
    assert app.db.lineage(k, 1)[0]["command"] == "survey.fit"
    app.submit(k, "把标题改成控制网", [])
    assert ready(app, k)["current"]["query"]["title"] == "控制网"
    app.submit(k, "撤销", [])
    assert ready(app, k)["current"] == state["current"]


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (lambda s: s.replace("check", "control"), "survey_count"),
        (lambda s: s.replace("001,", "000,", 1), "survey_rows"),
        (lambda s: s.replace("control", "bad", 1), "survey_rows"),
        (lambda s: s.replace("ref_e", "e"), "survey_header"),
        (lambda s: s.replace("500000,3320000", "3000000,500000", 1), "survey_extent"),
        (lambda s: s.replace("500001.2,3319998.5", "500001.2,400", 1), "survey_extent"),
        (lambda s: s.replace("500000,3320000", "nan,3320000", 1), "survey_rows"),
    ],
)
def test_K02_02_survey_invalid(change, error):
    data = change(survey_points())
    f = File(name="points.csv", content=base64.b64encode(data.encode()).decode())
    r = execute("survey.fit", Q, [f])
    assert r.error == error and not r.result


def test_K07_03_bad_survey_epsg_then_resume(tmp_path):
    app = Service(Project(tmp_path / "异常.smartapp"))
    k = app.db.create()
    app.submit(k, "求四参数", [sample()])
    assert ready(app, k)["entries"][-1]["choiceKind"] == "source_epsg"
    for code in ("EPSG:4326", "EPSG:12345", "EPSG:4526"):
        app.submit(k, code, [])
        assert ready(app, k)["entries"][-1]["choiceKind"] == "source_epsg"
    app.submit(k, "4547", [])
    assert ready(app, k)["entries"][-1]["choiceKind"] == "height_datum"
    app.submit(k, "1985国家高程基准", [])
    assert ready(app, k)["current"]["analysis"] == "survey"


@pytest.mark.parametrize(
    ("column", "good", "bad", "terms"),
    [
        (2, [500100, 3320200], [114, 30], ["源坐标", "疑似经纬度"]),
        (5, [500101, 3320202], [3320202, 500101], ["参考坐标", "颠倒"]),
    ],
)
def test_K02_02_legacy_survey_axis(column, good, bad, terms):
    lines = survey_points().splitlines()
    for values in (good, bad):
        row = lines[-1].split(",")
        row[column : column + 2] = [str(v) for v in values]
        source = "\n".join([*lines[:-1], ",".join(row)])
        f = File(name="测量.csv", content=base64.b64encode(source.encode()).decode())
        result = execute("survey.fit", Q, [f])
        if values == bad:
            assert result.error == "survey_extent" and all(
                term in "".join(result.notices) for term in terms
            )
            assert "007" in result.notices[0]
        else:
            assert not result.error


def test_K03_06_survey_cli(tmp_path):
    path = tmp_path / "平面点.csv"
    path.write_text(survey_points(legacy=True), encoding="utf-8-sig")
    code, r = invoke("survey.fit", "--params", json.dumps(Q), "--xy-order", "EN", "--input", str(path))
    assert code == 0 and r["results"][0]["result"]["stats"]["checks"] == 4
