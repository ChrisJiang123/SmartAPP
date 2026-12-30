"""A failed upload and the most recent successful version refer to different inputs."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_integer_raster import images
from test_lineage import run
from test_raster_nodata import raster
from test_raster_replacement import PROMPT, replacements


def errors():
    empty, duplicate, _ = replacements()
    return ([raster(), empty], [raster(), duplicate], list(images(2**56, 6, "uint64")))


@pytest.mark.parametrize(("which", "why"), [(0, "无数据值"), (1, "定位信息"), (2, "精度")])
def test_K01_04_K11_04_K18_03_error_identifies_kept_map_and_survives_reopen(tmp_path, which, why):
    path = tmp_path / "保留地图.smartapp"
    service = Service(Project(path))
    key = service.db.create()
    bad = errors()[which]
    first = run(service, key, PROMPT, bad)
    entry = first["entries"][-1]
    assert not first["current"] and "retainedVersion" not in entry
    assert "仍保留" not in entry["answer"]
    run(service, key, PROMPT, [raster(), replacements()[-1]])
    kept = run(service, key, "标题改成第一次复查")["current"]
    assert kept["version"] == 2
    data = service.db.raster(key, 2, archive=True)
    failed = run(service, key, PROMPT, bad)
    entry = failed["entries"][-1]
    assert failed["current"] == kept and not failed["pending"]
    assert entry.get("retainedVersion") == 2 and "version" not in entry
    assert why in entry["answer"] and "仍保留第 2 版" in entry["answer"]
    assert entry["answer"].count("。") <= 3
    reopened = Service(Project(path))
    assert reopened.state(key)["entries"][-1] == entry
    assert reopened.db.raster(key, 2, archive=True) == data
    control = run(reopened, key, PROMPT, list(images(2**53, 6, "uint64")))
    assert control["current"]["version"] == 3
    assert "retainedVersion" not in control["entries"][-1]
    assert run(reopened, key, "撤销")["current"] == kept


def test_K01_04_K11_04_do_not_turn_an_ordinary_instruction_into_a_file_request(tmp_path):
    service = Service(Project(tmp_path / "原结果.smartapp"))
    key = service.db.create()
    previous = run(service, key, PROMPT, [raster(), replacements()[-1]])["current"]
    failed = run(service, key, "阈值改成 -1")
    assert failed["current"] == previous and not failed["pending"]
    assert "retainedVersion" not in failed["entries"][-1]
