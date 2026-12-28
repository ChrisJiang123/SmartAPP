"""Synthetic fixtures for the archived two-table rehearsal. No trial files are embedded."""

import pytest
from replay_points import rehearse
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_csv_points import table
from test_gis import box, layer
from test_lineage import run


@pytest.mark.parametrize(
    "words",
    [
        "用 CSV 点表做 240 米缓冲区，与地块相交并统计覆盖面积。",
        "帮我用CSV点坐标做半径240米的缓冲区，按地块统计面积",
        "对CSV点位做240米缓冲，和地块相交",
    ],
)
def test_K18_02_K07_03_csv_needs_source_even_with_labelled_parcels(tmp_path, words):
    svc = Service(Project(tmp_path / "输入.smartapp"))
    key = svc.db.create()
    csv = table("北坐标,点号,东坐标,备注\n3300050,P,500050,示例", encoding="gb18030")
    parcels = layer("面", "Polygon", [box(500000)])
    ask = run(svc, key, words, [parcels, csv])
    assert ask["current"] is None and ask["entries"][-1]["choiceKind"] == "source_epsg"
    svc = Service(Project(tmp_path / "输入.smartapp"))
    current = run(svc, key, "EPSG:4547")["current"]
    assert current["covered"] == 10000 and current["query"]["radius"] == 240.0
    assert current["origins"]["sites_format"]["turn"] == current["origins"]["radius"]["turn"] == 1
    assert current["origins"]["sites_format"]["source"] == "user"
    assert run(svc, key, "改成 120 米")["current"]["query"]["sites_format"] == "csv"


def test_K01_08_sample_copy_origin_and_no_overwrite(tmp_path):
    data = tmp_path / "样例"
    data.mkdir()
    (data / "parcels.geojson").write_text(layer("面", "Polygon", [box(500000)]).content, encoding="utf8")
    (data / "01-check-UTF8.csv").write_text(
        "北坐标,点号,东坐标\n3300000,D,空\n3300010,,500050", encoding="utf8"
    )
    (data / "02-ready-GB18030.csv").write_text(
        "北坐标,点号,东坐标\n3300050,D,500050\n3300060,E,500060", encoding="gb18030"
    )
    initial = {p.name: p.read_bytes() for p in data.iterdir()}
    dest = tmp_path / "核对.smartapp"
    result = rehearse(data, dest)
    assert result["count"] == 1 and result["covered"] == 10000
    assert result["badRows"] == 2 and result["files"] == 2 and result["versions"] == 1
    with pytest.raises(FileExistsError):
        rehearse(data, dest)
    assert {p.name: p.read_bytes() for p in data.iterdir()} == initial
    db = Project(dest)
    sources = db.lineage(result["chat"], 1)[0]["sources"]
    assert len(sources) == 2 and sources[1]["source_epsg"] == 4547 and sources[1]["codec"] == "gb18030"


def test_K01_08_invalid_samples_never_create_partial_project(tmp_path):
    (tmp_path / "parcels.geojson").write_text("{}", encoding="utf8")
    dest = tmp_path / "空.smartapp"
    with pytest.raises(FileNotFoundError):
        rehearse(tmp_path, dest)
    assert not dest.exists()


@pytest.mark.parametrize("extra", ["，不要算东边", "，只算农田", "，再加一层100米", "，并输出其他文件"])
def test_K18_02_reject_extra_filters(extra):
    with pytest.raises(Issue):
        parse("用CSV点表做240米缓冲区" + extra, None, True)
