"""Only synthetic projects are committed as test logic. No archived values are embedded."""

import json

import pytest
from replay_samples import rehearse
from sa_tools.project import Project
from test_gis import box, layer
from test_replay_coordinates import row, save
from test_replay_project import cases


def archive(root):
    data = root / "examples/points"
    data.mkdir(parents=True)
    (data / "parcels.geojson").write_text(layer("面", "Polygon", [box(500000)]).content, encoding="utf8")
    (data / "01-check-UTF8.csv").write_text(
        "北坐标,点号,东坐标\n3300000,D,空\n3300010,,500050", encoding="utf8"
    )
    (data / "02-ready-GB18030.csv").write_text(
        "北坐标,点号,东坐标\n3300050,D,500050\n3300060,E,500060", encoding="gb18030"
    )
    (root / "bench/coordinates").mkdir(parents=True)
    (root / "bench/nlu").mkdir()
    save(root / "bench/coordinates/m0-12.jsonl", [row(i) for i in range(12)])
    cases(root / "bench/nlu/m0-150.jsonl")


def originals(root):
    return {p: p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_K01_08_reopen_all_three_in_another_directory(tmp_path):
    root = tmp_path / "外部 样例"
    archive(root)
    original = originals(root)
    dest = tmp_path / "验证 副本"
    summary = rehearse(root, dest)
    dest = dest.rename(tmp_path / "移动后的项目")
    report = (dest / "report.json").read_text(encoding="utf8")
    assert (
        summary
        == json.loads(report)
        == {
            "points": {"badRows": 2, "versions": 1, "files": 2},
            "coordinates": {"accepted": 12, "blocked": 12, "matched": 12},
            "flows": {"completed": 1, "blocked": 1, "reopened": 2},
        }
    )
    for name, n in (("points", 1), ("coordinates", 12), ("flows", 2)):
        assert len(Project(dest / (name + ".smartapp")).chats()) == n
    assert originals(root) == original
    with pytest.raises(FileExistsError):
        rehearse(root, dest)
    assert report == (dest / "report.json").read_text(encoding="utf8")


def test_K01_08_do_not_write_inside_archive(tmp_path):
    root = tmp_path / "input"
    archive(root)
    with pytest.raises(ValueError):
        rehearse(root, root / "bench" / "new")
    assert not (root / "bench" / "new").exists()


def test_K01_08_bad_last_input_cleans_intermediates(tmp_path):
    root = tmp_path / "input"
    archive(root)
    (root / "bench/nlu/m0-150.jsonl").write_text("[]", encoding="utf8")
    original = originals(root)
    with pytest.raises(ValueError):
        rehearse(root, tmp_path / "dest")
    assert originals(root) == original
    assert list(tmp_path.iterdir()) == [root]
