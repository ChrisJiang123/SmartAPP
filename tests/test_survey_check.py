import base64

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_archive import zipped
from test_csv_points import table
from test_helmert import sample as spatial
from test_lineage import run
from test_survey import sample, survey_points


@pytest.mark.parametrize("header", ['id,"unclosed', "id," + "s" * 1024])
def test_K01_03_summary_invalid_csv_header(header):
    f = table(header)
    check = execute("data.check", {}, [f])
    summary = execute("data.summary", {}, [f])
    assert check.error == "csv_header"
    assert summary.result["issues"] == ["csv_header"]
    assert "点表" in summary.result["summary"]


@pytest.mark.parametrize("file", [sample(), spatial()])
def test_K01_02_K01_03_pair_check_both_extents_without_fitting(file):
    f = file.model_copy(deep=True)
    check = execute("data.check", {}, [f])
    assert check.outcome == "unchanged"
    assert check.result["issues"] == []
    layer = check.result["layers"][0]
    assert layer["format"] == "survey"
    assert layer["controls"] == 4 and layer["checks"] == 4 and layer["count"] == 8
    assert "crs" not in layer and "fit" not in check.result
    assert len(layer["bounds"]) == len(layer["referenceBounds"]) == 4
    assert "源点" in "".join(check.notices) and "参考点" in "".join(check.notices)
    assert "未拟合" in check.result["summary"]
    assert f == file


def test_K07_03_K01_03_check_axis_then_resume_fit_after_restart(tmp_path):
    path = tmp_path / "项目.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    f = sample(legacy=True, reverse=True)
    item = zipped({"测量/同名点.csv": base64.b64decode(f.content)})
    ask = run(app, k, "这份数据有什么问题", [item])
    assert ask["pending"] and ask["entries"][-1]["choiceKind"] == "xy_order"
    app = Service(Project(path))
    result = run(app, k, "NE")
    assert result["current"] is None and result["pending"]
    entry = result["entries"][-1]
    assert "4 个控制点" in entry["answer"] and "未拟合" in entry["answer"]
    assert entry["inspection"][0]["bounds"] == [500000, 3320000, 500900, 3320600]
    done = run(app, k, "平面四参数，EPSG:4547，椭球高")
    assert done["current"]["stats"]["checks"] == 4
    source = app.db.lineage(k, 1)[0]["sources"][0]
    assert source["xy_order"] == "NE" and source["archive"]["member"] == "测量/同名点.csv"


def test_K01_03_invalid_pair_does_not_fall_back_to_ordinary_point_input():
    lines = survey_points().splitlines()
    lines[1] = lines[1].replace("control", "unknown")
    lines[3] = lines[3].replace("control", "bad")
    out = execute("data.check", {}, [table("\n".join(lines))])
    assert out.error == "survey_rows" and not out.result
    assert len(out.notices) == 2 and "第 2 行" in out.notices[0] and "第 4 行" in out.notices[1]


def test_K01_03_bad_spread_detected_before_fitting():
    lines = survey_points().splitlines()
    for i in range(1, 5):
        row = lines[i].split(",")
        row[2:4] = [str(500000 + i), "3320000"]
        lines[i] = ",".join(row)
    for cmd in ("data.check", "data.summary"):
        out = execute(cmd, {}, [table("\n".join(lines))])
        assert out.result["issues"] == ["survey_degenerate"]
        assert "fit" not in out.result


def test_K01_03_check_explicit_source_does_not_apply_it_to_reference():
    f = spatial().model_copy(update={"source_epsg": 4547})
    check = execute("data.check", {}, [f])
    assert check.result["issues"] == [] and check.result["layers"][0]["crs"] == 4547
    bad = f.model_copy(update={"source_epsg": 4526})
    check = execute("data.check", {}, [bad])
    assert check.result["issues"] == ["survey_extent"]
    assert "源坐标" in check.result["layers"][0]["detail"]
