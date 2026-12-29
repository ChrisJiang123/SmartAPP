"""Compare questions about check-point offsets with an explicit fit request."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_survey import sample

QUESTIONS = [
    "帮我看看这些检查点偏了多少",
    "用控制点对齐后，检查点还差多少",
    "请算一下这批检查点的误差有多大",
    "独立检查点差了多远",
]
BASIS = "ＥＰＳＧ：４５４７，椭球高"


@pytest.mark.parametrize("question", QUESTIONS)
@pytest.mark.parametrize("partial", [True, False])
def test_K07_03_K18_02_explain_check_point_offsets_after_restart(tmp_path, question, partial):
    root = tmp_path / "偏了多少.smartapp"
    app = Service(Project(root))
    batch = [sample(check_shift=0.03)]
    explicit = run(app, app.db.create(), "求平面四参数，" + BASIS, batch)
    key = app.db.create()
    first = question if partial else question + "，" + BASIS
    state = run(app, key, first, batch)
    if partial:
        assert state["pending"] and not state["current"]
        state = run(Service(Project(root)), key, BASIS)
    actual = state["current"]
    assert actual and actual["analysis"] == "survey" and actual["version"] == 1
    for name in ("query", "fit", "rows"):
        assert actual[name] == explicit["current"][name]
    assert state["entries"][0]["user"] == first
    assert state["entries"][-1]["answer"] == explicit["entries"][-1]["answer"]
    for name, quote in zip(("epsg", "datum"), BASIS.split("，"), strict=True):
        source = actual["origins"][name]
        assert source["quote"] == quote and source["turn"] == (2 if partial else 1)


@pytest.mark.parametrize(
    "words",
    [
        "检查点是否达标",
        "控制点差了多远",
        "用检查点对齐后，检查点还差多少",
        "只算东边的检查点偏了多少",
        "检查点偏了多少，忽略高程",
        "检查点偏了多少，把检查点移到参考位置",
        "检查点之间相距多远",
        "检查点还差多少，排除偏差最大的点",
        "检查点差了多少，按三维计算",
    ],
)
def test_K18_03_do_not_turn_other_questions_into_plane_fit(tmp_path, words):
    app = Service(Project(tmp_path / "限制.smartapp"))
    state = run(app, app.db.create(), words + "，" + BASIS, [sample()])
    assert not state["current"]


@pytest.mark.parametrize(
    "reply", ["椭球高，EPSG:4547", "EPSG:4547、椭球高", "椭球高；ＥＰＳＧ：４５４７"]
)
def test_K07_03_K02_02_basis_pair_only_answers_pending_survey(tmp_path, reply):
    app = Service(Project(tmp_path / "基准.smartapp"))
    batch = [sample()]
    standalone = run(app, app.db.create(), reply, batch)
    assert not standalone["current"]
    key = app.db.create()
    assert run(app, key, "求平面四参数，EPSG:4547", batch)["pending"]
    for bad in ["EPSG:4548，椭球高", "EPSG:4547，正常高", "椭球高，EPSG:4547，忽略异常点"]:
        state = run(app, key, bad)
        assert state["pending"] and not state["current"]
    current = run(app, key, reply)["current"]
    assert current and current["query"]["epsg"] == 4547 and current["query"]["datum"] == "椭球高"
    assert current["origins"]["datum"]["turn"] == 5
