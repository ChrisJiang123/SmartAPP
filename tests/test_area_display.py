import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run


@pytest.mark.parametrize(
    ("text", "metres", "unit"),
    [
        ("给学校做300米缓冲并按公顷输出", 300, "公顷"),
        ("学校周边0.5公里的地块面积 km²", 500, "平方公里"),
        ("学校周边半公里，按地块统计覆盖面积，以亩为单位。", 500, "亩"),
        ("学校周边三百米做缓冲区，按地块统计覆盖面积（亩）", 300, "亩"),
        ("CSV点表做300米缓冲，面积单位用亩", 300, "亩"),
        ("按公顷展示，学校周边一点五公里缓冲。", 1500, "公顷"),
    ],
)
def test_K18_02_K18_03_area_phrase(text, metres, unit):
    plan = parse(text, None, True)
    assert plan.action == "buffer" and plan.query["radius"] == metres
    assert plan.query["area_unit"] == unit
    if "CSV" in text:
        assert plan.query["sites_format"] == "csv"


@pytest.mark.parametrize(
    ("text", "unit", "factor"),
    [
        ("面积改用公顷，其他不变", "公顷", 1e-4),
        ("请把刚才的面积单位改为亩", "亩", 15 / 10000),
        ("把覆盖面积换算成平方千米，重新统计", "平方公里", 1e-6),
        ("按 km² 显示", "平方公里", 1e-6),
        ("面积显示单位改为 ＨＡ", "公顷", 1e-4),
        ("面积单位换成㎡", "平方米", 1.0),
    ],
)
def test_K03_04_K18_03_area_changes_preserve_square_metres(tmp_path, text, unit, factor):
    path = tmp_path / "量算.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    first = run(app, k, "学校周边300米缓冲，面积按亩显示", school())["current"]
    app = Service(Project(path))
    second = run(app, k, text)["current"]
    for key in ("crs", "dataset", "rows", "covered", "remaining", "zone", "parcels", "area", "mu"):
        assert second[key] == first[key]
    assert second["displayFactor"] == factor and second["displayUnit"] == unit
    assert second["displayArea"] == pytest.approx(10000 * factor)
    assert run(app, k, "撤销")["current"] == first
    assert run(app, k, "重做")["current"] == second
    smaller = run(app, k, "改到 50 米")["current"]
    assert smaller["displayUnit"] == unit and smaller["displayArea"] < second["displayArea"]
    assert smaller["query"]["site_label"] == "学校"


def test_K07_03_uncertain_distance_preserves_area(tmp_path):
    app = Service(Project(tmp_path / "询问.smartapp"))
    k = app.db.create()
    ask = run(app, k, "学校周边三百米或半公里缓冲区，按亩显示", school())
    assert ask["pending"] and ask["entries"][-1]["options"] == ["300米", "500米"]
    assert "radiusChoices" not in ask["entries"][-1]["bufferRequest"]
    assert run(app, k, "改为1 00米")["entries"][-1]["options"] == ["300米", "500米"]
    out = run(app, k, "500米")["current"]
    assert out["query"]["radius"] == 500 and out["displayUnit"] == "亩"
    assert out["displayArea"] == pytest.approx(15)


@pytest.mark.parametrize(
    "text",
    [
        "学校周边2 km²缓冲",
        "学校周边300米，半径请按亩显示",
        "学校周边300米，单位为亩，地块面积前五名",
        "学校周边300米，按亩和公顷显示",
        "学校周边300米，按公顷显示并导出成果包",
        "把半径换成公顷",
        "按亩筛选前五个地块",
    ],
)
def test_K07_03_units_are_not_filters_or_radii(text):
    with pytest.raises(Issue):
        parse(text, None, True)


def test_K07_03_whole_parcel_is_not_coverage(tmp_path):
    app = Service(Project(tmp_path / "范围.smartapp"))
    k = app.db.create()
    first = run(app, k, "离水源50米以内的地块", school())["current"]
    assert first["analysis"] == "near"
    assert run(app, k, "面积改成公顷")["current"] == first
