"""A diagnosis can return an actionable reading choice without changing any file."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import files
from test_lineage import run
from test_shp import point


@pytest.mark.parametrize("encoding", ["gbk", "utf8"])
def test_K01_03_K01_04_choose_correct_decoding_and_resume_check(tmp_path, encoding):
    path = tmp_path / "检查.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    inputs = point(encoding, "水源") + [files()[1]]
    originals = {f.name: f.content for f in inputs}
    state = run(app, key, "这份数据有什么问题", inputs)
    row = state["entries"][-1]
    assert state["current"] is None and row["choiceKind"] == "codec"
    assert "乱码" in row["answer"] and "原文件" in row["answer"]
    matches = [word for word in row["options"] if "水源" in word]
    assert len(matches) == 1
    app = Service(Project(path))
    checked = run(app, key, matches[0])
    assert checked["current"] is None
    last = checked["entries"][-1]
    assert len(last["inspection"]) == 2 and "未发现常见" in last["answer"]
    assert not any(layer["issues"] for layer in last["inspection"])
    result = run(app, key, "500米")["current"]
    assert result["count"] == 1
    sources, _ = app.db.files(result["dataset"])
    assert {f.name: f.content for f in sources} == originals
    assert {f.name: f.content for f in inputs} == originals
    source = next(f for f in sources if f.name.endswith(".shp"))
    assert source.codec == ("utf-8" if encoding == "utf8" else "gbk")
