"""Do not silently count a pixel whose difference is below the typed threshold."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import DetailedIssue
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_zonal import parcels

PREFIX = "比较两期影像，第1波段，阈值"
SUFFIX = "，按地块统计变化面积，地块源 EPSG:4547"
LONG = "5.0000000000000001"


@pytest.mark.parametrize(
    "value", [LONG, "4.9999999999999999", "0.10000000000000001", "５．０００００００００００００００１"]
)
@pytest.mark.parametrize("suffix", ["", SUFFIX])
def test_K07_03_K18_03_never_round_the_typed_threshold(value, suffix):
    with pytest.raises(DetailedIssue, match="params") as exc:
        parse(PREFIX + value + suffix, None, True)
    assert "阈值" in exc.value.notice and "精度" in exc.value.notice


@pytest.mark.parametrize("zonal", [True, False])
def test_K07_03_K18_03_never_reinterpret_equality_as_a_change(tmp_path, zonal):
    path = tmp_path / "临界值.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    data = pair()
    if zonal:
        data.append(parcels([(0, -20, 40, 0)]))
    tail = SUFFIX if zonal else ""
    blocked = run(app, key, PREFIX + LONG + tail, data)
    assert not blocked["current"] and "精度" in blocked["entries"][-1]["answer"]
    first = run(app, key, PREFIX + "5.0000" + tail, data)["current"]
    assert first["version"] == 1 and first["stats"]["area"] == 200
    assert first["origins"]["threshold"]["quote"] == "阈值5.0000"
    result = run(Service(Project(path)), key, "阈值改为" + LONG)
    assert result["current"] == first and "精度" in result["entries"][-1]["answer"]
    second = run(app, key, "阈值改为5.000000000000001")["current"]
    assert second["version"] == 2 and second["stats"]["area"] == 0
    assert run(app, key, "撤销")["current"] == first


def test_K07_03_K18_03_partial_reply_retains_the_earlier_band(tmp_path):
    app = Service(Project(tmp_path / "补阈值.smartapp"))
    key = app.db.create()
    waiting = run(app, key, PREFIX.removesuffix("，阈值"), pair())
    retry = run(app, key, "阈值" + LONG)
    assert retry["pending"] == waiting["pending"] and not retry["current"]
    assert "精度" in retry["entries"][-1]["answer"]
    current = run(app, key, "阈值5.000")["current"]
    assert current["version"] == 1 and current["stats"]["area"] == 200
    assert current["origins"]["band"]["turn"] == 1
    assert current["origins"]["threshold"]["turn"] == 3
