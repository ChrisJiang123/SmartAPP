"""Only the source or reference label actually assigned to a coordinate may be shown."""

import pytest
from sa_tools.registry import execute
from test_csv_points import table
from test_survey import Q, survey_points


def shifted(axis, reference, index, prefix=False):
    data = [line.split(",") for line in survey_points(legacy=True, reverse=axis == "NE").splitlines()]
    if prefix:
        for row in data[1:]:
            for start in (2, 5):
                j = start + int(axis == "NE")
                row[j] = str(float(row[j]) + 38000000)
    j = 5 if reference else 2
    row = data[index]
    row[j], row[j + 1] = row[j + 1], row[j]
    return table("\n".join(",".join(row[::-1]) for row in data), xy_order=axis)


@pytest.mark.parametrize("reference", [True, False])
@pytest.mark.parametrize("axis", ["EN", "NE"])
@pytest.mark.parametrize(("index", "kind"), [(3, "控制点"), (8, "检查点")])
@pytest.mark.parametrize("epsg", [4547, 4526])
def test_K02_02_K18_03_swap_reports_actual_heading_roles_one_point(reference, axis, index, kind, epsg):
    f = shifted(axis, reference, index, epsg == 4526)
    before = f.model_copy(deep=True)
    r = execute("survey.fit", Q | {"epsg": epsg}, [f])
    assert f == before and not r.result and r.error == "survey_extent"
    assert len(r.notices) == 1
    issue = r.notices[0]
    role = "参考坐标" if reference else "源坐标"
    pair = ["ref_x", "ref_y"] if reference else ["x", "y"]
    cols = ["3", "2"] if reference else ["6", "5"]
    if axis == "NE":
        pair.reverse()
        cols.reverse()
    expected = [
        role + "有 1 个点",
        f"第 {index + 1} 行",
        f"{kind}「{index - 1:03d}」",
        "颠倒",
        "、".join(pair),
        "第 " + "、".join(cols) + " 列",
    ]
    assert all(token in issue for token in expected), issue
    if not reference:
        check = execute("data.check", {}, [f.model_copy(update={"source_epsg": epsg})])
        assert check.result["layers"][0]["detail"] == issue


def test_K02_02_extent_detail_never_uses_swapped_order_when_not_declared():
    f = shifted("EN", False, 8)
    first = execute("survey.fit", Q, [f.model_copy(update={"xy_order": None})])
    assert first.choice["kind"] == "xy_order" and not first.notices
