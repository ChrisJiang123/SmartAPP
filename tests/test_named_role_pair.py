"""B04 and B08 are product identifiers, never positions in a file."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_ndvi import scene

NAMES = [
    ("计算单景 NDVI，近红外 B08，红光 B04。", "近红外 B08，红光 B04"),
    ("计算 NDVI，红光是Ｂ０４、近红外是Ｂ０８", "红光是Ｂ０４、近红外是Ｂ０８"),
    ("用 B08 和 B04 计算 NDVI", "B08 和 B04"),
    ("请用红光 B04 与近红外 B08 求植被指数", "红光 B04 与近红外 B08"),
]


@pytest.mark.parametrize("words,quote", NAMES)
@pytest.mark.parametrize("labels", [("B08", "B04"), ("B04", "B08"), ("", ""), ("NIR", "Red")])
def test_K18_03_K07_03_RS_F02_roles_without_indices(tmp_path, words, quote, labels):
    path = tmp_path / "波段顺序.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, words, [scene(labels=labels)])
    supplied = "B04" not in labels
    if supplied:
        assert state["pending"] and not state["current"]
        entry = state["entries"][-1]
        assert entry["needNdvi"] and "第几层" in entry["answer"]
        assert set(entry["pendingOrigins"]) == {"named_pair"}
        state = run(Service(Project(path)), key, "近红外第1层、红光第2层")
    result = state["current"]
    assert result and result["analysis"] == "ndvi" and result["version"] == 1
    assert result["origins"]["named_pair"] == {
        "value": True,
        "source": "user",
        "quote": quote,
        "turn": 1,
    }
    red = 2 if supplied else labels.index("B04") + 1
    for role, level in [("red_band", red), ("nir_band", 3 - red)]:
        source = result["origins"][role]
        assert result["query"][role] == level == source["value"]
        assert source["source"] == ("user" if supplied else "inferred")
        if supplied:
            assert source["turn"] == 2


@pytest.mark.parametrize(
    "pair",
    [
        "近红外B04，红光B08",
        "红光B04、红光B04",
        "红光第4层和近红外B08",
        "近红外B08，红光B04，只算北边",
        "近红外B08，红光B04，排除水体",
        "近红外B08，红光B04，第1波段",
    ],
)
def test_K07_03_RS_F02_conflicting_or_incomplete_roles_do_not_run(tmp_path, pair):
    app = Service(Project(tmp_path / "冲突.smartapp"))
    state = run(app, app.db.create(), "计算单景NDVI，" + pair, [scene(labels=("B08", "B04"))])
    assert not state["current"] and not state["entries"][-1].get("needNdvi")


def test_K18_03_RS_F02_named_roles_never_override_contradictory_metadata(tmp_path):
    app = Service(Project(tmp_path / "标注.smartapp"))
    state = run(app, app.db.create(), NAMES[0][0], [scene(labels=("B08 Red", "B04 NIR"))])
    assert not state["current"] and "冲突" in state["entries"][-1]["answer"]
