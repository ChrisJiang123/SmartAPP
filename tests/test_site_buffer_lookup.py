"""A named site's buffer is the same computation when the user starts with 查."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run
from test_site_columns import SELECTION, sites


@pytest.mark.parametrize("site", ["学校", "医院", "车站", "消防站", "公园", "小区", "商店"])
@pytest.mark.parametrize("words", ["查{}0.8公里缓冲", "查一下{}周边800米缓冲区", "请查询{}八百米缓冲区"])
def test_K18_02_K18_03_short_form_preserves_the_site_role_and_radius(tmp_path, site, words):
    app = Service(Project(tmp_path / "半径.smartapp"))
    point = sites(**SELECTION)
    point.name = site + ".csv"
    files = [point, school()[1]]
    before = [f.model_dump() for f in files]
    regular = run(app, app.db.create(), site + "周边800米缓冲区", files)
    actual = run(app, app.db.create(), words.format(site), files)
    output = actual["current"]
    assert output and output["query"]["site_label"] == site
    for key in ("query", "rows", "water", "covered"):
        assert output[key] == regular["current"][key]
    assert output["origins"]["radius"]["value"] == 800
    assert actual["entries"][-1]["answer"] == regular["entries"][-1]["answer"]
    assert [f.model_dump() for f in files] == before


@pytest.mark.parametrize(
    "words",
    [
        "查学校和医院800米缓冲区",
        "查学校0.8公里缓冲区外的地块",
        "只查学校800米缓冲区里最大的地块",
        "查学校8 00米缓冲区",
        "查医院800米缓冲区",
        "查学校800米缓冲区，把地块移到东边",
    ],
)
def test_K18_03_incomplete_scope_does_not_trigger_a_different_operation(tmp_path, words):
    app = Service(Project(tmp_path / "限定.smartapp"))
    state = run(app, app.db.create(), words, [sites(**SELECTION), school()[1]])
    assert not state["current"]
