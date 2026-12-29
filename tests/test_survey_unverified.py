"""An explicit request for an unverified basis must override any convenience defaults."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_lineage import run
from test_survey import sample

GOAL = "检查测绘控制点和检查点的误差"
EXPLICIT = {"epsg": "EPSG:4547", "datum": "椭球高"}
KIND = {"epsg": "source_epsg", "datum": "height_datum"}
UNKNOWN = [
    ("投影你定", ("epsg",)),
    ("共同投影由您来决定", ("epsg",)),
    ("投影你来选", ("epsg",)),
    ("投影、高程基准均待核实", ("epsg", "datum")),
    ("ＥＰＳＧ 编号：待核实", ("epsg",)),
    ("不知道点表的坐标系", ("epsg",)),
    ("高程系统未提供", ("datum",)),
    ("高程基准未知", ("datum",)),
    ("垂直基准不清楚", ("datum",)),
    ("投影和高程基准都不知道", ("epsg", "datum")),
    ("投影你定，高程基准未知", ("epsg", "datum")),
    ("高程基准不详；投影也不确定", ("epsg", "datum")),
]


@pytest.mark.parametrize(("phrase", "missing"), UNKNOWN)
def test_K07_03_K18_03_reconfirm_uncertain_survey_fields_only(phrase, missing, tmp_path):
    path = tmp_path / "未核实.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    f = sample().model_copy(update={"source_epsg": 4547, "height_datum": "椭球高"})
    before = f.model_copy(deep=True)
    state = run(app, k, GOAL + "，" + phrase + "。", [f])
    for name in missing:
        entry = state["entries"][-1]
        assert state["pending"] and state["current"] is None
        assert entry["choiceKind"] == KIND[name]
        assert "测量记录" in entry["answer"] and "核实" in entry["answer"]
        assert "4547" not in entry["answer"] and "1985" not in entry["answer"]
        assert not entry["options"] and name not in entry["pendingOrigins"]
        app = Service(Project(path))
        state = run(app, k, EXPLICIT[name])
    out = state["current"]
    assert out["analysis"] == "survey" and f == before
    for field in KIND:
        record = out["origins"][field]
        if field in missing:
            assert record["source"] == "user" and record["quote"] == EXPLICIT[field]
        else:
            assert record["source"] == "inferred"


@pytest.mark.parametrize(
    "phrase",
    [
        "投影未知，EPSG:4547",
        "椭球高，高程基准不详",
        "垂直基准未知，1956 黄海高程系",
        "投影待核实，投影带为 38",
        "高程基准不详，高程系统未知",
        "请先处理投影未知的问题",
        "测量记录里的高程基准未知，请保留说明",
        "1956 黄海高程系",
        "黄海高程基准",
        "高程基准为1956",
        "EPSG:4,547",
        "EPSG:4547，1985",
    ],
)
def test_K02_02_K18_03_declared_and_uncertain_or_unsupported_conflict(phrase):
    with pytest.raises(Issue):
        parse(GOAL + "，" + phrase, None, True)


def test_K07_03_K18_03_unverified_after_an_earlier_result(tmp_path):
    app = Service(Project(tmp_path / "新一轮.smartapp"))
    k = app.db.create()
    source = sample().model_copy(update={"source_epsg": 4547, "height_datum": "椭球高"})
    first = run(app, k, "求四参数", [source])["current"]
    state = run(app, k, GOAL + "，高程基准未知")
    assert state["pending"] and state["current"] == first
    again = run(app, k, "你决定")
    assert again["pending"] and again["current"] == first
    second = run(app, k, "同一项目独立高程")["current"]
    assert second["version"] == 2 and second["query"]["datum"] == "同一项目独立高程"
    assert second["origins"]["datum"]["quote"] == "同一项目独立高程"
    assert first["query"]["datum"] == "椭球高"


@pytest.mark.parametrize(
    ("initial", "follow"),
    [
        ("检查点残差，椭球高", "检查点残差，EPSG:4547，高程基准未知"),
        ("检查点残差，EPSG:4547", "检查点残差，投影未知，椭球高"),
    ],
)
def test_K07_03_no_reuse_if_followup_disputes_a_known_reference(tmp_path, initial, follow):
    app = Service(Project(tmp_path / "补答.smartapp"))
    k = app.db.create()
    one = run(app, k, initial, [sample()])
    two = run(app, k, follow)
    assert one["pending"] and two["pending"] and two["current"] is None
    assert "测量记录" in two["entries"][-1]["answer"]
    done = run(app, k, "检查点残差，EPSG:4547，椭球高")
    assert done["current"]["query"]["epsg"] == 4547


def test_K07_03_unknown_basis_survives_first_axis_choice(tmp_path):
    app = Service(Project(tmp_path / "轴序.smartapp"))
    k = app.db.create()
    f = sample(legacy=True).model_copy(update={"source_epsg": 4547, "height_datum": "椭球高"})
    start = run(app, k, GOAL + "，投影、高程基准均待核实", [f])
    assert start["entries"][-1]["choiceKind"] == "xy_order"
    nxt = run(app, k, "EN")
    assert nxt["entries"][-1]["choiceKind"] == "source_epsg"
    assert not nxt["entries"][-1]["options"] and not nxt["current"]
    done = run(app, k, "检查点残差，EPSG:4547，椭球高")
    assert done["current"]["origins"]["datum"]["turn"] == 3
    assert done["current"]["origins"]["epsg"]["turn"] == 3


@pytest.mark.parametrize(
    ("phrase", "field"),
    [
        ("高程基准待核对", "datum"),
        ("垂直基准未核实", "datum"),
        ("高程系统暂未确认", "datum"),
        ("高程基准没提供", "datum"),
        ("平面投影未核实", "epsg"),
        ("共同投影未填写", "epsg"),
        ("EPSG 编号待核对", "epsg"),
        ("投影编号没核对", "epsg"),
        ("投影先随意选", "epsg"),
    ],
)
def test_K18_03_K07_03_keep_known_half_of_reference(phrase, field):
    expected = {"epsg": 4546} if field == "datum" else {"datum": "椭球高"}
    known = "EPSG:4546" if field == "datum" else "椭球高"
    assert parse(GOAL + "，" + known + "；" + phrase, None, True).query == expected


@pytest.mark.parametrize("datum", ["1985 国家高程基准", "椭球高", "同一项目独立高程"])
@pytest.mark.parametrize("label", ["", "高程基准为", "共同高程系统采用", "高程基准均为"])
def test_K18_03_K07_03_quoted_joint_reference(datum, label, tmp_path):
    app = Service(Project(tmp_path / "声明.smartapp"))
    k = app.db.create()
    state = run(app, k, GOAL + "，" + label + datum + "，共同投影 ＥＰＳＧ：４５４７。", [sample()])
    out = state["current"]
    assert out["query"]["datum"] == datum and out["query"]["epsg"] == 4547
    assert out["origins"]["datum"]["quote"] == datum
    assert out["origins"]["epsg"]["quote"] == "ＥＰＳＧ：４５４７"


@pytest.mark.parametrize("label", ["投影使用", "源和参考点的平面投影均使用"])
def test_K18_03_K07_03_explicit_projected_basis(label):
    assert parse(GOAL + "，" + label + " EPSG:4546，椭球高", None, True).query == {
        "epsg": 4546,
        "datum": "椭球高",
    }


@pytest.mark.parametrize(
    "phrase",
    ["独立高程", "共同高程系统采用独立高程", "椭球高未验证", "源和参考点的平面投影均使用地方坐标系"],
)
def test_K18_03_K02_02_refuse_unsupported_height_or_projection(phrase):
    with pytest.raises(Issue):
        parse(GOAL + "，" + phrase, None, True)
