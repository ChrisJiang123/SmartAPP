"""Use assigned centres, not valid pairs or an area divided by cell size."""

import json

import pytest
from sa_agent.point_request import parcel_request
from sa_agent.work import Service
from sa_tools.project import Project
from test_cli import invoke
from test_legacy_zone_rows import unstamped
from test_legacy_zone_totals import original_layout
from test_lineage import run
from test_parcel_lookup import BUFFER, mapped, parcel
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "text,label",
    [
        ("地块5有几个像元", "5"),
        ("地块0的像元总数是多少", "0"),
        ("地块6的总像元数", "6"),
        ("地块6的像元数量是多少", "6"),
        ("地块2里一共有多少个像元", "2"),
        ("地块1内有多少像元", "1"),
        ("请查看地块“05  北”的像元数", "05  北"),
        ("第03号地块共几个像元", "03"),
        ("编号为南湾的地块有多少个像元", "南湾"),
        ("宗地编号为西区的像元总数量是多少", "西区"),
    ],
)
def test_K03_01_K07_06_one_appointed_parcel(text, label):
    assert parcel_request(text) == {"parcel_id": label, "zone_metric": "assigned_count"}


@pytest.mark.parametrize("original", [False, True])
def test_K01_05_K03_01_K07_06_K18_03_all_assigned_centres_even_with_missing_values(tmp_path, original):
    path = tmp_path / "总像元.smartapp"
    app, key, _ = zone_map(path)
    if original:
        unstamped(app, key, lambda data: original_layout(data, drawings=False))
    before = app.state(key, strict_result=True)["current"]
    # Each row has four centres at E offsets 5,15,25,35. The shared
    # lower-left centre belongs to 2. Both centres in 6 are invalid.
    for name, count, phrase in [
        ("0", 1, "分得 1 个像元，其中 0 个有效"),
        ("1", 0, "没有像元中心"),
        ("2", 1, "分得 1 个像元，其中 1 个有效"),
        ("3", 0, "边界"),
        ("4", None, "影像范围外"),
        ("5", 2, "分得 2 个像元，其中 2 个有效"),
        ("6", 2, "分得 2 个像元，其中 0 个有效"),
    ]:
        params = {"parcel_id": name, "zone_metric": "assigned_count"}
        reply = parcel(app, key, **params)
        assert not reply.error and reply.outcome == "unchanged"
        assert reply.result["zoneCount"] == {"field": "assigned_count", "count": count}
        if name == "6":
            code, data = invoke(
                "project.parcels", "--project", str(path), "--chat", key, "--params", json.dumps(params)
            )
            assert code == 0 and data["results"][0]["result"] == reply.result
        state = run(app, key, f"地块{name}的像元总数是多少")
        entry = state["entries"][-1]
        assert state["current"] == before and entry["parcelLookup"] == reply.result
        assert phrase in entry["answer"] and "距离" not in entry["answer"]
        if count == 0:
            assert "分得 0 个像元" in entry["answer"]
        if count is None:
            assert "0 个" not in entry["answer"]


def test_K01_05_K03_01_K07_06_K18_03_total_is_read_only_and_scoped_to_the_selected_version(tmp_path):
    path = tmp_path / "第一版.smartapp"
    app, key, first = zone_map(path)
    for words in (
        "地块5的像元总数是多少亩",
        "地块5有几个像元并把阈值改成4",
        "地块5的像元总数和有效像元数",
        "地块5的总像元数，删除这块地",
    ):
        state = run(app, key, words)
        entry = state["entries"][-1]
        assert state["current"] == first and "parcelLookup" not in entry
        assert "请一次只问" in entry["answer"] and "距离" not in entry["answer"]
    for words in ("地块500m有几个像元", "地块500米的总像元数"):
        assert "编号放在引号里" in run(app, key, words)["entries"][-1]["answer"]
    latest = run(app, key, "阈值改成4")["current"]
    previous = run(app, key, "第1版地块6的像元总数是多少")["entries"][-1]
    assert previous["parcelLookup"]["version"] == 1 and "分得 2 个像元" in previous["answer"]
    reopened = Service(Project(path)).state(key, strict_result=True)
    assert reopened["current"] == latest and reopened["entries"][-1] == previous
    other, name, _ = mapped(tmp_path / "缓冲区.smartapp", BUFFER)
    assert "两期影像" in run(other, name, "地块0有几个像元")["entries"][-1]["answer"]
