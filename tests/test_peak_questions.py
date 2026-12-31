"""Follow up on a common-point fit without reusing the attachments as new input."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_command_phrases import UTTERANCES
from test_lineage import run
from test_peak_lookup import checked, displaced, lookup


@pytest.mark.parametrize(
    "phrase,metric,target",
    [
        ("哪个检查点的平面残差最大", "horizontal", "check1"),
        ("请定位平面残差最大的独立检查点", "horizontal", "check1"),
        ("第1版检查点平面残差最大的是哪个点？", "horizontal", "check1"),
        ("高程残差绝对值最大的检查点是哪个", "height", "check2"),
        ("帮我在图上找到第1版高程残差绝对值最大的检查点", "height", "check2"),
        ("哪个独立检查点的高程残差的绝对值最大？", "height", "check2"),
    ],
)
def test_K07_06_K07_16_only_designated_metric_is_used(tmp_path, phrase, metric, target):
    app, key, first = checked(tmp_path / "复查.smartapp")
    y = run(app, key, phrase)
    assert y["current"] == first and not y["pending"]
    last = y["entries"][-1]
    assert last["pointLookup"] == lookup(app, key, peak=metric).result
    assert last["pointLookup"]["point"]["id"] == target
    answer = last["answer"]
    assert target in answer and "第 1 版" in answer and "逐点" in answer
    if metric == "height":
        assert "绝对值" in answer and "7 米" in answer and "-7 米" in answer
    else:
        assert "平面残差" in answer and "5 米" in answer
    assert "合格" not in answer and "超限" not in answer
    assert run(app, key, "撤销")["current"] is None


def test_K07_06_K07_16_missing_axis_unsupported_and_combined_questions(tmp_path):
    app, key, first = checked(tmp_path / "只读.smartapp")
    for phrase in ["哪个检查点的残差最大", "哪个检查点的高程残差最大", "检查点哪个残差最大"]:
        y = run(app, key, phrase)
        entry = y["entries"][-1]
        assert "绝对值" in entry["answer"] and "平面残差" in entry["answer"]
        assert y["current"] == first and "pointLookup" not in entry
    for phrase in [
        "哪个控制点的平面残差最大",
        "定位平面残差最大的检查点并删除",
        "哪个检查点的平面残差最大，改为500米",
    ]:
        y = run(app, key, phrase)
        assert y["current"] == first and "pointLookup" not in y["entries"][-1]
    y = run(app, key, "查找地心残差长度最大的检查点")
    assert "没有地心残差" in y["entries"][-1]["answer"]
    assert y["current"] == first


def test_K07_06_report_all_or_declare_limited_list(tmp_path):
    for n, offsets in [(2, {1: (0, 0, 5), 3: (0, 0, -5)}), (4, {})]:
        app, key, first = checked(tmp_path / f"并列{n}.smartapp", offsets)
        entry = run(app, key, "哪个检查点的高程残差绝对值最大")["entries"][-1]
        assert "point" not in entry["pointLookup"]
        answer = entry["answer"]
        assert "并列" in answer and f"{n} 个" in answer
        if n == 2:
            assert "check1" in answer and "check3" in answer and "前 3" not in answer
        else:
            assert "前 3" in answer and "check2" in answer and "check3" not in answer
        assert app.db.read(key)["current"] == first


def test_K01_04_K07_06_pending_reply_after_spatial_question(tmp_path):
    folder = tmp_path / "继续.smartapp"
    app = Service(Project(folder))
    key = app.db.create()
    phrase = UTTERANCES["survey.helmert"][1][0]
    first = run(app, key, phrase, [displaced()])["current"]
    question = run(app, key, "比较两期影像，第1波段", pair())
    assert question["pending"]
    y = run(app, key, "定位地心残差长度最大的检查点")
    assert y["current"] == first and y["pending"] == question["pending"]
    entry = y["entries"][-1]
    assert entry["pointLookup"]["point"]["id"] == "P6" and "地心残差长度" in entry["answer"]
    state = run(Service(Project(folder)), key, "阈值5")
    assert state["current"]["stats"]["changed"] == 2
    assert state["current"]["origins"]["band"]["turn"] == 2
