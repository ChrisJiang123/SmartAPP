"""An ID may be a literal field value or a temporary number in the source file."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_gis import files
from test_identifier_source import mixed_keys
from test_lineage import run
from test_parcel_lookup import BUFFER, NEAR, mapped
from test_zonal_lookup import zone_map


@pytest.mark.parametrize(
    "question,text,identifier,field,num",
    [
        (NEAR, "地块001的编号从哪来", "001", "id", 1),
        (BUFFER, "请查一下第 1 版的 001 号地块编号是怎么来的？", "001", "id", 1),
        (NEAR, "地块东区的编号来源", "东区", "properties.编号", 2),
        (NEAR, "地块“东区”的编号来源", "东区", "properties.编号", 2),
        (BUFFER, "第1版的宗地编号“东区”的编号是自动生成的吗", "东区", "properties.编号", 2),
        (NEAR, "3号地块的编号是自动生成的吗", "3", "position", 3),
        (BUFFER, "查第1版的地块3的编号从哪里来", "3", "position", 3),
    ],
)
def test_K07_03_K07_06_K07_16_find_origin_without_reselecting(
    tmp_path, question, text, identifier, field, num
):
    app = Service(Project(tmp_path / "编号来源.smartapp"))
    key = app.db.create()
    first = run(app, key, question, mixed_keys())["current"]
    result = run(app, key, text)
    assert result["current"] == first and not result["pending"]
    entry = result["entries"][-1]
    answer = entry["answer"]
    assert f"第 1 版的地块“{identifier}”" in answer
    assert f"第 2 个文件“地块.geojson”的第 {num} 个要素" in answer
    assert entry["parcelLookup"]["identifierSource"]["field"] == field
    assert ("首尾空白" in answer) == (num == 1)
    if num == 3:
        assert "临时编号" in answer and "顺序" in answer and "position" not in answer
    else:
        assert f"字段 {field}" in answer and "临时编号" not in answer
    assert "不应显示" not in answer and "未入选" not in answer
    assert answer.count("。") <= 3


def test_K07_03_K07_06_K18_03_reject_edits_and_ambiguous_ids(tmp_path):
    app, key, first = mapped(tmp_path / "不更改.smartapp", BUFFER, ("００１", "800m", "西  2"))
    for phrase, label in [
        ("第1版的地块００１编号来源", "００１"),
        ('地块"800m"的编号从哪来', "800m"),
        ("“西  2”号宗地的编号来源", "西  2"),
    ]:
        item = run(app, key, phrase)["entries"][-1]
        assert item["parcelLookup"]["id"] == label and "字段 id" in item["answer"]
    for phrase in [
        "地块800米的编号从哪来",
        "地块800m编号来源",
        "800米号地块的编号来源",
        "地块００１的编号从哪来，改成400米",
        "改地块００１的编号为2",
        "地块００１和地块2的编号来源",
        "第1块地的编号来源",
    ]:
        result = run(app, key, phrase)
        assert result["current"] == first and not result["pending"]
        assert "parcelLookup" not in result["entries"][-1]
    assert "地块编号" in run(app, key, "地块800米的编号从哪来")["entries"][-1]["answer"]
    assert "附件" in run(app, key, "地块００１的编号来源", files())["entries"][-1]["answer"]
    app, key, original = zone_map(tmp_path / "分区.smartapp")
    one = run(app, key, "5号地块的编号来源")
    assert one["current"] == original and "GeoJSON" in one["entries"][-1]["answer"]
