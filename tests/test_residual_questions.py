"""One requested residual must remain tied to the literal point and its version."""

import pytest
from sa_agent.point_request import point_request
from sa_agent.work import Service
from sa_tools.project import Project
from test_helmert import sample as spatial
from test_lineage import run
from test_lookup_receipt import alter
from test_peak_lookup import checked
from test_point_residual import HELMERT
from test_survey import sample


@pytest.mark.parametrize(
    "phrase,label,field",
    [
        ("测点004的东残差是多少米？", "004", "deltaE"),
        ("请查询第1版的点号：Ａ１０北残差", "Ａ１０", "deltaN"),
        ('查一下点号"北塘  1"的高差残差是多少米', "北塘  1", "deltaH"),
        ("第1版的第1号点高程残差多少", "1", "deltaH"),
        ("帮我查看测点“南  区”的平面残差", "南  区", "horizontal"),
        ("第1版的点号 P6 的地心残差长度是多少", "P6", "spatial"),
    ],
)
def test_K07_06_K07_16_single_residual_question(phrase, label, field):
    expected = {"point_id": label, "residual": field}
    if "第1版" in phrase:
        expected["version"] = 1
    assert point_request(phrase) == expected


def test_K07_06_K18_03_read_signed_checks_controls_and_old_result(tmp_path):
    path = tmp_path / "逐点核对.smartapp"
    app, key, first = checked(path)
    for phrase, label, field, number in [
        ("测点check1的东残差是多少米", "check1", "东残差", -3),
        ("点号check1的北残差", "check1", "北残差", -4),
        ("第check2号点高程残差多少", "check2", "高差残差", -7),
        ("测点check1的平面残差是多少", "check1", "平面残差", 5),
    ]:
        response = run(app, key, phrase)
        entry = response["entries"][-1]
        reading = entry["pointLookup"]["residual"]
        assert reading["value"] == number and response["current"] == first
        assert f"第 1 版检查点“{label}”的{field}为 {reading['value']} 米" in entry["answer"]
        assert ("预测值减参考值" in entry["answer"]) == (number < 0)
        assert "合格" not in entry["answer"]
    second = run(app, key, HELMERT, [spatial()])["current"]
    row = second["rows"][0]
    ctrl = run(app, key, "查询点号P0的地心残差长度")["entries"][-1]
    assert f"第 2 版控制点“P0”的地心残差长度为 {row['spatial']} 米" in ctrl["answer"]
    old = run(app, key, "第1版的测点check2的高差残差")
    assert old["current"] == second
    assert old["entries"][-1]["pointLookup"]["residual"]["value"] == -7
    reopened = Service(Project(path))
    assert reopened.state(key)["entries"][-1] == old["entries"][-1]
    assert run(reopened, key, "撤销")["current"] == first
    assert run(reopened, key, "重做")["current"] == second


def test_K03_02_K07_16_keep_point_id_and_block_extra_actions(tmp_path):
    app = Service(Project(tmp_path / "前导零.smartapp"))
    key = app.db.create()
    first = run(app, key, "求四参数，EPSG:4547，椭球高", [sample(check_shift=0.03)])["current"]
    entry = run(app, key, "测点004的东残差是多少米")["entries"][-1]
    assert entry["pointLookup"]["point"]["id"] == "004"
    assert entry["pointLookup"]["residual"]["value"] == first["rows"][4]["deltaE"]
    for text in (
        "测点4的东残差",
        "测点004的东残差是多少毫米",
        "点号004的地心残差长度",
        "测点004的高程残差绝对值",
        "测点004的高程残差，转回经纬度",
        "测点004的北残差和东坐标",
        "第004号点的东残差，撤销",
    ):
        response = run(app, key, text)
        assert response["current"] == first and response["pending"] is None
        assert "pointLookup" not in response["entries"][-1]


@pytest.mark.parametrize("change", ["lost", "role", "field", "value"])
def test_K07_06_K18_03_verify_single_residual_receipt(tmp_path, change):
    path = tmp_path / "留存.smartapp"
    app, key, first = checked(path)
    run(app, key, "测点check2的高程残差")

    def edit(entry):
        if change == "lost":
            del entry["lookupStamp"]
        else:
            entry["pointLookup"]["residual"][change] = {
                "role": "control",
                "field": "horizontal",
                "value": 7,
            }[change]

    alter(app, key, edit)
    state = Service(Project(path)).state(key, strict_result=True)
    entry = state["entries"][-1]
    assert state["current"] == first
    assert "pointLookup" not in entry and "重新询问" in entry["answer"]
