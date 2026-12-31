"""Do not move or mislabel the boundary of a proximity search or a buffer."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import DetailedIssue
from sa_tools.project import Project
from test_gis import files
from test_lineage import run
from test_uncovered import dataset

BELOW = "499.99999999999994"
ROUNDED = "499.99999999999999"
SEARCH = "找出水源周边{}米内的地块"


@pytest.mark.parametrize(
    "template",
    [
        SEARCH,
        "做缓冲区，半径{}米",
        "做{}米缓冲区，按亩显示",
        "半径{}米或300米，统计地块覆盖面积，按亩显示",
        "半径{}米，源 EPSG:4547，计算投影 EPSG:4547，做缓冲区",
    ],
)
@pytest.mark.parametrize("value", [ROUNDED, "500.00000000000001", "499.99999999999997"])
def test_K07_01_K18_03_precision_checked_after_conversion(template, value):
    with pytest.raises(DetailedIssue, match="params") as exc:
        parse(template.format(value), None, True)
    assert "精度" in exc.value.notice and "距离" in exc.value.notice


def test_K07_01_K07_20_K18_03_tangent_parcel_and_one_step_below(tmp_path):
    folder = tmp_path / "距边界.smartapp"
    app = Service(Project(folder))
    key = app.db.create()
    blocked = run(app, key, SEARCH.format(ROUNDED), files())
    assert not blocked["current"] and blocked["pending"]
    assert "精度" in blocked["entries"][-1]["answer"]
    first = run(app, key, SEARCH.format(BELOW))
    result = first["current"]
    assert result["count"] == 0 and result["query"]["radius"] == float(BELOW)
    assert result["origins"]["radius"]["quote"] == BELOW + "米"
    assert BELOW + " 米以内" in first["entries"][-1]["answer"]
    reopened = Service(Project(folder))
    rejected = run(reopened, key, "改为" + ROUNDED + "米")
    assert rejected["current"] == result and "精度" in rejected["entries"][-1]["answer"]
    second = run(reopened, key, "改为500.000米")
    assert second["current"]["version"] == 2 and second["current"]["count"] == 1
    assert second["current"]["rows"][0]["distance"] == 500
    assert "500 米以内" in second["entries"][-1]["answer"]
    assert run(reopened, key, "撤销")["current"] == result
    assert run(reopened, key, "重做")["current"] == second["current"]


@pytest.mark.parametrize(
    "text,expected",
    [
        ("做缓冲区，半径500.0001米", "500.0001"),
        ("做500.0001米缓冲区，按亩显示", "500.0001"),
        ("找出水源周边０．４９９９９９９９９９９９９９９９公里内的地块", "499.9999999999999"),
        ("做缓冲区，半径0.5000001公里", "500.0001"),
        ("找出水源周边499.9999米内的地块", "499.9999"),
    ],
)
def test_K07_01_K18_03_reply_uses_the_distance_that_was_measured(tmp_path, text, expected):
    app = Service(Project(tmp_path / "回显.smartapp"))
    state = run(app, app.db.create(), text, files())
    assert state["current"]["query"]["radius"] == float(expected)
    assert expected + " 米" in state["entries"][-1]["answer"]


def test_K07_20_K18_03_precision_checked_before_preparing_a_download(tmp_path):
    app = Service(Project(tmp_path / "修订范围.smartapp"))
    key = app.db.create()
    first = run(app, key, "半径10米缓冲区，面积按亩显示", dataset())["current"]
    refused = run(app, key, "把半径改成" + ROUNDED + "米，重新统计并导出 ZIP")
    assert refused["current"] == first and "精度" in refused["entries"][-1]["answer"]
    assert "bufferBundle" not in refused["entries"][-1]
    result = run(app, key, "把半径改成25.50001米，重新统计并导出 ZIP")
    assert result["current"]["query"]["radius"] == 25.50001
    assert result["entries"][-1]["bufferBundle"]["version"] == 2
    assert "25.50001 米" in result["entries"][-1]["answer"]


def test_K07_01_K07_20_pending_choices_survive_a_rounded_reply(tmp_path):
    folder = tmp_path / "候选.smartapp"
    app = Service(Project(folder))
    key = app.db.create()
    first = run(app, key, "半径300米或500米，统计地块覆盖面积，按亩显示", files())
    old_options = first["entries"][-1]["options"]
    assert old_options == ["300米", "500米"]
    reopened = Service(Project(folder))
    refused = run(reopened, key, ROUNDED + "米")
    assert not refused["current"] and refused["pending"] == first["pending"]
    assert refused["entries"][-1]["options"] == old_options
    assert "精度" in refused["entries"][-1]["answer"]
    retry = run(reopened, key, "500米")["current"]
    assert retry["query"]["radius"] == 500 and retry["displayUnit"] == "亩"
    assert retry["origins"]["radius"]["turn"] == 3
