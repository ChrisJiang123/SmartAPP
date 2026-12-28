import json

import pytest
from sa_agent.distance import normalize
from sa_spec.models import File
from sa_tools.registry import describe, execute


def layer(name, kind, coords, epsg=4547):
    return File(
        name=name + ".geojson",
        content=json.dumps(
            {
                "type": "FeatureCollection",
                "crs": {"type": "name", "properties": {"name": f"EPSG:{epsg}"}},
                "features": [
                    {
                        "type": "Feature",
                        "id": str(i),
                        "geometry": {"type": kind, "coordinates": g},
                        "properties": {},
                    }
                    for i, g in enumerate(coords)
                ],
            }
        ),
    )


def box(e):
    return [[[e, 3300000], [e + 100, 3300000], [e + 100, 3300100], [e, 3300100], [e, 3300000]]]


def files():
    return [
        layer("水源", "Point", [[500000, 3300000]]),
        layer("地块", "Polygon", [box(500500), box(500700), box(499000)]),
    ]


Q = {"radius": 500, "unit": "m", "side": "all", "title": "测试"}


def test_K03_01_K03_03_gis_boundary():
    assert describe("gis.near")["schema"]["additionalProperties"] is False
    res = execute("gis.near", Q, files())
    assert res.outcome == "changed" and not res.losses
    assert res.result["count"] == 1 and res.result["mu"] == 15
    assert res.result["rows"][0]["distance"] == 500
    assert execute("gis.near", Q | {"radius": 800}, files()).result["mu"] == 30


@pytest.mark.parametrize(
    "bad",
    [
        {"radius": "500"},
        {"radius": True},
        {"unit": "km"},
        {"radius": -1},
        {"radius": float("nan")},
        {"radius": float("inf")},
        {"shell": "x"},
        {"side": "north"},
        {"title": ""},
    ],
)
def test_K03_02_reject_before_read(bad):
    res = execute("gis.near", Q | bad, [])
    assert res.outcome == "projectUnchanged" and res.error == "params" and not res.result


def test_gis_invalid_ring():
    bad = box(500000)
    bad[0].pop()
    assert execute("gis.near", Q, [files()[0], layer("地块", "Polygon", [bad])]).error == "geometry"


def test_K09_01_gis_cgcs_mixed():
    # At the central meridian 114 E, easting is exactly 500 km.
    water = layer("水源", "Point", [[114, 30]], 4490)
    from pyproj import Transformer

    _, north = Transformer.from_crs(4490, 4547, always_xy=True).transform(114, 30)
    outline = [
        [[500100, north], [500110, north], [500110, north + 20], [500100, north + 20], [500100, north]]
    ]
    a = execute("gis.near", Q, [water, layer("地块", "Polygon", [outline])])
    assert a.result["rows"][0]["distance"] == pytest.approx(100, abs=0.001)
    assert a.result["area"] == pytest.approx(200)


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("半个公里", 500),
        ("一公里半", 1500),
        ("零点三公里", 300),
        ("二百零五点二五米", 205.25),
        ("五百米", 500),
        ("1.25万米", 12500),
    ],
)
def test_gis_migrated_distance(raw, expected):
    assert float(normalize(raw).removesuffix("米")) == expected
