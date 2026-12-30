"""The suggested edit must invert only the declared zone prefix."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_lineage import run
from test_six_degree import points


@pytest.mark.parametrize(
    ("code", "changed", "prefix"),
    [
        (4547, 4526, False),
        (4526, 4547, True),
        (4498, 4509, True),
        (4509, 4498, False),
    ],
)
def test_K02_02_K11_04_K01_04_edit_zone_prefix_then_reopen(tmp_path, code, changed, prefix):
    path = tmp_path / "提示和地图.smartapp"
    service = Service(Project(path))
    key = service.db.create()
    first = run(service, key, f"EPSG:{code}", points(4490))["current"]
    assert first["query"]["prefix"] is prefix and first["crs"] == code
    update = "去掉带号" if prefix else "加带号"
    second = run(service, key, update)["current"]
    assert second["query"]["prefix"] is not prefix and second["crs"] == changed
    assert second["query"]["meridian"] == first["query"]["meridian"]
    assert second["query"].get("width") == first["query"].get("width")
    assert second["dataset"] == first["dataset"]
    reopened = Service(Project(path))
    assert run(reopened, key, "撤销")["current"] == first
    assert run(reopened, key, "重做")["current"] == second
