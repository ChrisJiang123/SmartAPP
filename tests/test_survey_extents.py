"""Check every supplied coordinate pair before fitting, including the last row."""

import math

import pytest
from sa_agent.work import Service
from sa_crs.plane import inside_area
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_lineage import run
from test_survey import Q, survey_points


def capacity(count=10000, swap_at=9999):
    lines = ["id,role,e,n,h,ref_e,ref_n,ref_h"]
    for i in range(count):
        e, n = 500000 + (i % 100) * 5, 3320000 + (i // 100) * 5
        role = "check" if i % 2 else "control"
        a, b = e + 1.2, n - 1.5
        if i == swap_at:
            a, b = b, a
        lines.append(f"{i},{role},{e},{n},25,{a},{b},25.3")
    return table("\n".join(lines))


def mixed_errors():
    lines = [row.split(",") for row in survey_points().splitlines()]
    lines[-1][2:4] = ["114.26", "30.5"]
    lines[-2][5] = "38500001"
    return table("\n".join(",".join(row) for row in lines))


def test_K18_03_K02_02_last_of_ten_thousand_is_checked():
    f = capacity()
    reply = execute("survey.fit", Q, [f])
    assert reply.error == "survey_extent" and len(reply.notices) == 1
    assert all(s in reply.notices[0] for s in ("9999", "参考坐标", "颠倒"))
    layer = execute("data.check", {}, [f]).result["layers"][0]
    assert layer["controls"] == layer["checks"] == 5000


def test_K18_03_K02_02_both_roles_before_first_fit(tmp_path):
    source = mixed_errors()
    errors = execute("survey.fit", Q, [source])
    assert errors.error == "survey_extent" and not errors.result
    src, ref = errors.notices
    assert "007" in src and "疑似经纬度" in src and "源坐标" in src
    assert "006" in ref and "参考坐标" in ref
    app = Service(Project(tmp_path / "坐标检查.smartapp"))
    result = run(app, app.db.create(), "平面四参数，EPSG:4547，椭球高", [source])
    assert not result["current"] and result["entries"][-1]["problems"] == errors.notices


def test_K18_03_K02_02_count_each_role_without_listing_full_file():
    f = table(survey_points())
    reply = execute("survey.fit", Q | {"epsg": 4526}, [f])
    assert reply.error == "survey_extent" and len(reply.notices) == 2
    for role, notice in zip(("源坐标", "参考坐标"), reply.notices, strict=True):
        assert role in notice and "8 个点" in notice and "第 38 带" in notice
        assert "000" in notice and "007" not in notice
    checked = execute("data.check", {}, [f.model_copy(update={"source_epsg": 4526})]).result["layers"][0]
    assert "8 个点" in checked["detail"] and "参考坐标" not in checked["detail"]
    rows = [line.split(",") for line in survey_points().splitlines()]
    for row in rows[1:]:
        for i in [2, 5]:
            row[i] = str(38000000 + float(row[i]))
    prefixed = table("\n".join(",".join(row) for row in rows))
    assert not execute("survey.fit", Q | {"epsg": 4526}, [prefixed]).error
    reply = execute("survey.fit", Q, [prefixed])
    assert reply.error == "survey_extent" and len(reply.notices) == 2
    assert all("8 个点" in m for m in reply.notices)


@pytest.mark.parametrize(
    "lon,lat,accept",
    [
        (175, 10, True),
        (-175, -10, True),
        (0, 0, False),
        (math.inf, 0, False),
        (175, math.nan, False),
        (200, 0, False),
    ],
)
def test_K18_03_K02_02_crossing_antimeridian(lon, lat, accept):
    assert inside_area((170, -20, -170, 20), lon, lat) == accept
