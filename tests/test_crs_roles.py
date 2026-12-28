import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_crs import roles
from sa_spec.models import Issue
from sa_tools.project import Project
from test_buffer_guide import layers
from test_declared_buffer import school
from test_lineage import run


@pytest.mark.parametrize(
    "text",
    [
        "用源 EPSG:4490 的 CSV 点表，按计算投影 EPSG:4547 做 100 米缓冲区，与地块相交。",
        "计算投影 EPSG:4547，源坐标系为 EPSG:4490，100米缓冲区",
        "输入坐标系：ｅｐｓｇ：４４９０，目标投影采用 EPSG 4547，做一百米缓冲",
        "源坐标系 EPSG 4490，计算坐标系 EPSG 4547，学校周边0.1公里",
        "按计算 EPSG:4547 做100m缓冲区，源 EPSG:4490",
        "输入数据投影使用 EPSG：4490，目标坐标系设为 EPSG：4547，做半径100m缓冲",
    ],
)
def test_K07_03_K18_04_named_pairs_preserve_roles(text):
    result = parse(text, None, True)
    assert result.action == "buffer"
    assert {k: result.query[k] for k in ("source", "epsg", "radius")} == {
        "source": 4490,
        "epsg": 4547,
        "radius": 100,
    }
    assert (result.query.get("sites_format") == "csv") == ("CSV" in text)


@pytest.mark.parametrize(
    "declaration",
    [
        "EPSG:4490 转 EPSG:4547",
        "EPSG:4490，计算投影EPSG:4547",
        "源EPSG:4490，EPSG:4547",
        "源EPSG:4490，源EPSG:4547",
        "计算投影EPSG:4547，计算投影EPSG:4546",
        "源EPSG:4490，计算投影EPSG:4547，另用EPSG:4546",
        "源坐标系4490，计算投影4547",
        "源EPSG:4490，计算投影4547",
        "源坐标系，计算投影EPSG:4547",
        "源EPSG:4490，计算投影EPSG:",
        "源EPSG:4547.0，计算投影EPSG:4547",
        "源EPSG:4490，计算投影EPSG:4547或4546",
        "源EPSG:4490，计算投影EPSG:4547、4546",
        "源EPSG:4490，计算投影EPSG:4547，4546",
        "源EPSG:4490，计算投影EPSG:4547，源坐标系还可能是4326",
        "源EPSG:4490，计算投影EPSG:4547米",
        "源EPSG:4490，计算投影EPSG:4326",
        "源EPSG:4490，计算投影EPSG:999999",
        "源EPSG:4979，计算投影EPSG:4547",
        "源EPSG:4490，计算投影EPSG:2263",
        "EPSG:4547+4546",
        "EPSG:4547，改用4546",
        "源EPSG:4490或目标投影EPSG:4547",
        "EPSG:4547，9",
        "4548、EPSG:4547",
        "EPSG:4547/",
        "源EPSG:4490，按EPSG:4547",
    ],
)
def test_K02_02_K07_03_unsafe_to_assume_roles(declaration):
    with pytest.raises(Issue):
        parse(declaration + "，学校100米缓冲区", None, True)


def test_K02_02_missing_transform_blocks_suggestions(monkeypatch):
    from pyproj import Transformer
    from pyproj.exceptions import ProjError

    def unavailable(source, target, **kwargs):
        assert (source, target) == (4490, 4547)
        assert kwargs == {"always_xy": True, "allow_ballpark": False}
        raise ProjError("test transform unavailable")

    monkeypatch.setattr(Transformer, "from_crs", unavailable)
    for length in ("2", "100米"):
        with pytest.raises(Issue, match="transform_missing"):
            parse("源 EPSG:4490，计算投影 EPSG:4547，学校周边" + length + "缓冲", None, True)
    assert parse("学校周边100米，EPSG:4547", None, True).action == "buffer"


def test_K07_03_competing_survey_codes_are_not_heights():
    good = "测绘精度检查，EPSG:4547，1985 国家高程基准"
    q = parse(good, None, True).query
    assert q["epsg"] == 4547 and q["datum"] == "1985 国家高程基准"
    for tail in ("或4546", "，改用4546", "→4546", "，4546"):
        with pytest.raises(Issue, match="survey_references"):
            parse(good.replace("4547", "4547" + tail), None, True)


def test_K07_03_normalized_spans_and_unnamed_codes():
    text = "计算投影epsg:4547,源epsg4490,1000米缓冲区"
    rest, items = roles.split_vector(text)
    assert rest == " , ,1000米缓冲区"
    assert [(v.role, v.code, text[v.start : v.end]) for v in items] == [
        ("epsg", 4547, "计算投影epsg:4547"),
        ("source", 4490, "源epsg4490"),
    ]
    for text in ("epsg4547、epsg4548", "epsg4548与epsg4547"):
        assert [v.role for v in roles.split_vector(text)[1]] == [None, None]
    assert roles.split_vector("学校周边4547米") == ("学校周边4547米", [])


@pytest.mark.parametrize(
    ("text", "radius"),
    [
        ("EPSG:4547，4548米缓冲", 4548),
        ("EPSG4547，4548.25米缓冲", 4548.25),
        ("4548米缓冲，EPSG:4547", 4548),
        ("EPSG4547，1.5km缓冲", 1500),
    ],
)
def test_K07_03_four_digit_lengths_are_not_codes(text, radius):
    q = parse(text, None, True).query
    assert q["source"] == q["epsg"] == 4547 and q["radius"] == radius


def test_K02_02_K07_03_order_and_quotes_after_invalid_answer(tmp_path):
    path = tmp_path / "声明.smartapp"
    svc = Service(Project(path))
    k = svc.db.create()
    source = "输入数据坐标系为 ＥＰＳＧ：４４９０"
    target = "目标投影采用 EPSG 4547"
    ask = run(svc, k, target + "，学校周边一百米缓冲", layers())
    assert ask["pending"] and "源" in ask["entries"][-1]["answer"]
    bad = run(svc, k, "源 EPSG 4490 或 4326")
    assert bad["pending"] and bad["current"] is None
    svc = Service(Project(path))
    out = run(svc, k, source)["current"]
    assert out["crs"] == 4547
    assert out["origins"]["source"]["quote"] == source and out["origins"]["source"]["turn"] == 3
    assert out["origins"]["epsg"]["quote"] == target and out["origins"]["epsg"]["turn"] == 1
    assert out["origins"]["radius"]["quote"] == "一百米"
    other = run(svc, k, "学校周边100米缓冲区，按 EPSG:4547", school())["current"]
    assert other["origins"]["shared_crs"]["quote"] == "按 EPSG:4547"
