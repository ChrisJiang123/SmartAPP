import math

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import describe, execute
from test_gis import Q, box, files, layer
from test_service import ready


def test_K18_02_tangent_is_not_coverage():
    result = execute("gis.buffer", Q, files())
    assert not result.error and describe("gis.buffer")["deterministic"]
    assert result.result["count"] == 0
    assert result.result["covered"] == 0
    assert result.result["remaining"] == 30000
    assert result.result["outside"] == result.result["zoneArea"]
    assert execute("gis.near", Q, files()).result["count"] == 1


def test_K18_03_overlap_deduplicated():
    water = layer("水源", "Point", [[500000, 3300000]] * 2)
    parcel = layer("地块", "Polygon", [box(500000)])
    result = execute("gis.buffer", Q | {"radius": 50}, [water, parcel]).result
    zone = 128 * 50**2 * math.sin(math.pi / 128)
    assert result["zoneArea"] == pytest.approx(zone)
    assert result["covered"] == pytest.approx(zone / 4)
    assert result["remaining"] == pytest.approx(10000 - zone / 4)
    assert result["outside"] == pytest.approx(zone * 3 / 4)
    assert result["rows"][0]["covered"] == result["covered"]
    assert result["parcels"][0]["coverage"]["type"] in ("MultiPolygon", "Polygon")
    assert result["mode"] == "explore" and "covered" in result


@pytest.mark.parametrize("sentence", ["我要那个缓冲区分析", "帮我做缓冲分析", "水源缓冲区"])
def test_K18_04_buffer_followup(tmp_path, sentence):
    svc = Service(Project(tmp_path / "项目.smartapp"))
    key = svc.db.create()
    svc.submit(key, sentence, files())
    first = ready(svc, key)
    assert first["pending"] and first["entries"][-1]["options"]
    svc.submit(key, "五百米", [])
    current = ready(svc, key)["current"]
    assert current["covered"] == 0
    svc.submit(key, "改成 800 米", [])
    updated = ready(svc, key)["current"]
    assert updated["covered"] > 10000 and updated["count"] == 2
    svc.submit(key, "退回去", [])
    assert ready(svc, key)["current"] == current
