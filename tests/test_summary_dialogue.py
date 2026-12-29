"""Ask for an attachment summary in one turn; never substitute a full analysis."""

import base64

import pytest
from sa_agent import work
from sa_spec import zh
from sa_tools.project import Project
from sa_tools.registry import execute
from test_archive import sample_zip, zipped
from test_gis import files
from test_lineage import run
from test_ndvi import scene

PACK = ["看看这个压缩包里有什么", "请列出 ZIP 里的数据", "压缩包里有哪些文件"]
PLAIN = ["帮我概括一下这批文件", "数据摘要", "这些文件里有什么"]


@pytest.mark.parametrize("text", PACK + PLAIN)
def test_K18_02_K01_03_one_sentence_routes_archive_summary(tmp_path, monkeypatch, text):
    app = work.Service(Project(tmp_path / "清点.smartapp"))
    k = app.db.create()
    calls = []

    def record(name, *args, **kwargs):
        calls.append(name)
        return execute(name, *args, **kwargs)

    monkeypatch.setattr(work, "execute", record)
    result = run(app, k, text, [sample_zip()] if text in PACK else files())
    entry = result["entries"][-1]
    assert not result["current"] and result["pending"]
    assert ("data.unpack" in calls) == (text in PACK)
    assert calls[-1] == "data.summary" and not any(name.startswith(("gis.", "rs.")) for name in calls)
    assert len(entry["inspection"]) == len(entry["notices"]) == 2
    assert all(
        row["name"] in note and row["summary"] in note
        for row, note in zip(entry["inspection"], entry["notices"], strict=True)
    )
    assert "2" in entry["answer"]
    if text in PACK:
        assert "现场资料.zip" in entry["archiveNote"]
    followup = run(app, k, "离水源500米以内的地块有哪些")
    assert followup["current"]["version"] == 1


def test_K18_02_K01_02_scope_requires_archive(tmp_path):
    app = work.Service(Project(tmp_path / "范围.smartapp"))
    k = app.db.create()
    assert run(app, k, PACK[0], files())["entries"][-1]["answer"] == zh.ERRORS["zip_scope"]
    assert (
        run(app, k, PACK[0], [sample_zip(), scene()])["entries"][-1]["answer"] == zh.ERRORS["zip_scope"]
    )


def test_K18_02_K01_03_mixed_zip_survives_reopen(tmp_path):
    path = tmp_path / "多种格式.smartapp"
    app = work.Service(Project(path))
    k = app.db.create()
    item = zipped(
        {
            "数据/原片.tif": base64.b64decode(scene().content),
            "点.geojson": files()[0].content,
            "坏片.tif": b"invalid",
        }
    )
    state = run(app, k, PACK[1], [item])
    assert state["pending"] and not state["current"]
    app = work.Service(Project(path))
    entry = run(app, k, PACK[2])["entries"][-1]
    assert [l["name"] for l in entry["inspection"]] == ["原片.tif", "点.geojson", "坏片.tif"]
    assert "1" in entry["answer"] and entry["inspection"][-1]["issues"]
    assert "invalid" not in str(entry)


def test_K18_03_K01_03_multiple_rasters_may_be_listed_but_not_ordered(tmp_path):
    app = work.Service(Project(tmp_path / "影像顺序.smartapp"))
    k = app.db.create()
    raw = base64.b64decode(scene().content)
    several = zipped({"早.tif": raw, "晚.tif": raw})
    assert execute("data.unpack", {}, [several]).error == "zip_order"
    assert execute("rs.change", {"band": 1, "threshold": 5}, [several]).error == "zip_order"
    checked = execute("data.summary", {}, [several])
    assert not checked.error and len(checked.result["layers"]) == 2
    state = run(app, k, PACK[0], [several])
    assert not state["current"] and state["pending"]
    assert "前后" in state["entries"][-1]["archiveNote"]
    blocked = run(app, k, "比较两期影像，第1波段，阈值5")
    assert not blocked["current"] and blocked["entries"][-1]["answer"] == zh.ERRORS["zip_order"]
