"""A literal identifier must denote the same row in a reply and a copied project."""

import shutil

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_project_points import project_points


@pytest.mark.parametrize(
    "names",
    [("A 10", "A  10"), ("10 米", "10  米"), ("001  渠", "001 渠"), ("A B", "A" + " " * 78 + "B")],
)
def test_K01_04_K07_06_K07_12_K07_16_lookup_and_find_distinct_ids_after_copy(tmp_path, names):
    path = tmp_path / "原测点.smartapp"
    service, key, first = project_points(path, names)
    assert [row["id"] for row in first["rows"]] == list(names)
    assert first["rows"][0]["east"] != first["rows"][1]["east"]
    for name in names:
        run(service, key, f"定位点号“{name}”")
    copy = shutil.copytree(path, tmp_path / "独立副本.smartapp")
    restored = Service(Project(copy))
    entries = restored.db.read(key)["entries"]
    for number, (name, point) in enumerate(zip(names, first["rows"], strict=True), 2):
        entry = entries[number - 1]
        assert entry["pointLookup"]["point"] == point
        assert f"“{name}”" in entry["answer"]
        (hit,) = restored.db.search_chats(name, locate=True)["hits"]
        start, stop = hit["offsets"]
        assert hit["turn"] == number and hit["part"] == "user"
        assert entry["user"][start:stop] == name
    second = run(restored, key, "加带号")["current"]
    assert second["version"] == 2
    for name, original in zip(names, first["rows"], strict=True):
        previous = run(restored, key, f"定位第1版的测点“{name}”")
        assert previous["current"] == second
        assert previous["entries"][-1]["pointLookup"]["point"] == original
    assert service.db.read(key)["current"] == first
