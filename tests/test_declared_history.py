"""One feature moves into range. The answer must still refer to the requested version."""

import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_identifier_source import mixed_keys
from test_lineage import run
from test_parcel_lookup import NEAR, parcel


def test_K01_04_K07_06_K11_07_chinese_id_before_and_after_radius_change(tmp_path):
    path = tmp_path / "编号历史.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    first = run(app, key, NEAR, mixed_keys())["current"]
    assert [row["id"] for row in first["rows"]] == ["001"]
    second = run(app, key, "改成800米")["current"]
    assert [row["id"] for row in second["rows"]] == ["001", "东区"]
    reader = Service(Project(shutil.copytree(path, tmp_path / "复查.smartapp")))
    for words, num, hit in [
        ("第1版的编号为东区的地块入选了吗", 1, False),
        ("第 2 版的地块东区的面积是多少", 2, True),
        ("第1版的地块编号是东区的编号来源", 1, False),
        ("标出编号为东区的宗地", 2, True),
    ]:
        reply = run(reader, key, words)
        entry = reply["entries"][-1]
        assert reply["current"] == second and not reply["pending"]
        saved = entry["parcelLookup"]
        assert saved["id"] == "东区" and saved["version"] == num
        assert saved["hit"] is hit and ("row" in saved) == hit
        raw = parcel(reader, key, version=num, parcel_id="东区")
        assert saved.get("row") == raw.result.get("row")
        if "来源" in words:
            assert saved["identifierSource"]["field"] == "properties.编号"
            assert saved["identifierSource"]["feature"] == 2
        if "面积" in words:
            assert "整块面积为 10000" in entry["answer"]
        if "入选" in words:
            assert "未入选" in entry["answer"]
    assert run(reader, key, "撤销")["current"] == first
    assert run(reader, key, "重做")["current"] == second
    assert len(app.db.read(key)["entries"]) == 2
