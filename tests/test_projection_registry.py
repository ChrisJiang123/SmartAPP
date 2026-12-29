"""Never recommend the right strip with the wrong EPSG number."""

from types import SimpleNamespace

import pytest
from pyproj import CRS
from pyproj.enums import PJType
from sa_crs import guide
from sa_spec import zh
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_buffer_guide import layers


@pytest.fixture(autouse=True)
def empty_cache():
    guide._zones.cache_clear()
    yield
    guide._zones.cache_clear()


@pytest.fixture(scope="module")
def records():
    return {i.code: i for i in guide.query_crs_info(auth_name="EPSG", pj_types=PJType.PROJECTED_CRS)}


@pytest.mark.parametrize(
    "source,code,bad,lng,lat",
    [
        (4326, "32650", "32750", 117, 30),
        (4326, "32750", "32650", 117, -30),
        (4326, "32650", "32651", 117, 30),
        (4490, "4547", "4548", 114, 30),
    ],
)
def test_K02_01_K18_03_mismatched_epsg_does_not_enter_cache(
    source, code, bad, lng, lat, records, monkeypatch
):
    record = records[code]
    broken = record._replace(code=bad)
    bounds = [lng, lat, lng, lat]
    pool = [broken]
    monkeypatch.setattr(guide, "query_crs_info", lambda **_: pool)
    result = guide.common(source, bounds, bounds, 100)
    assert result["candidate"] is None and result["reason"] == zh.GUIDE_UNAVAILABLE
    assert not guide._zones.cache_info().currsize
    with pytest.raises(Issue, match="crs"):
        guide.point_candidate(source, bounds)
    pool[0] = record
    assert guide.common(source, bounds, bounds, 100)["candidate"]["epsg"] == int(code)
    assert guide.point_candidate(source, bounds)["epsg"] == int(code)


@pytest.mark.parametrize(
    "error",
    [
        "empty",
        "moved",
        "invalid",
        "name",
        "code",
        "missing",
        "numeric",
        "fraction",
        "authority",
        "deprecated",
        "duplicate",
        "bounds",
        "extra",
        "none",
    ],
)
def test_K02_01_K18_03_unsupported_records_are_advisory_only(monkeypatch, records, error):
    record = records["4547"]
    values = {
        "empty": {"area_of_use": None},
        "moved": {"area_of_use": SimpleNamespace(bounds=(112.5, 1, 115.5, 50))},
        "invalid": {"area_of_use": SimpleNamespace(bounds=(0, 1, None, 45))},
        "name": {"name": None},
        "code": {"code": "04547"},
        "missing": {"code": None},
        "numeric": {"code": 4547},
        "fraction": {"code": 4547.2},
        "authority": {"auth_name": "LOCAL"},
        "deprecated": {"deprecated": True},
        "duplicate": {},
        "bounds": {"area_of_use": SimpleNamespace(bounds=())},
        "extra": {"area_of_use": SimpleNamespace(bounds=(112.5, 20, 115.5, 45, 0))},
        "none": {"area_of_use": SimpleNamespace(bounds=None)},
    }
    pool = [record._replace(**values[error])]
    if error == "duplicate":
        pool.append(record)
    monkeypatch.setattr(guide, "query_crs_info", lambda **_: pool)
    q = {"source": 4490, "radius": 100}
    result = execute("gis.buffer_projection", q, layers())
    assert result.result["candidate"] is None and result.result["reason"] == zh.GUIDE_UNAVAILABLE
    assert not guide._zones.cache_info().currsize
    params = q | {"epsg": 4547, "unit": "m", "side": "all", "title": "手工指定"}
    selected = execute("gis.buffer", params, layers())
    assert selected.result["crs"] == 4547 and selected.result["projectionGuide"]["candidate"] is None
    assert any(zh.GUIDE_UNAVAILABLE in s for s in selected.notices)


def test_K02_01_K18_03_all_available_bands_bind_to_the_authority(records):
    for source, size in [(4490, 21), (4326, 120)]:
        zones = guide._zones(source)
        assert len(zones) == size
        for code, label, (west, south, east, north) in zones:
            lng = (west + east) / 2
            lat = (south + north) / 2
            centroid = [lng, lat, lng, lat]
            target = CRS.from_epsg(code)
            assert records[str(code)].name == target.name and target.geodetic_crs.to_epsg() == source
            point = guide.point_candidate(source, centroid)
            assert point["epsg"] == code and point["label"] == label
            point["limits"].clear()
            assert guide.common(source, centroid, centroid, 1)["candidate"]["limits"] == [
                west,
                south,
                east,
                north,
            ]
