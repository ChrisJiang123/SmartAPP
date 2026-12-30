"""Compare registered projected point extents against the archived inverse and area check."""

import hashlib
from collections.abc import Callable

from pyproj import CRS, Transformer
from replay_professional import DIGESTS, select
from sa_tools.registry import execute
from test_gis import layer

HASHES = {
    "core/sg_crs/projected.py": "f25d1a8cce6c7473aa589f74c8e51456f8e7c485ed277d58cdb1a0b755ff96ff",
    "smartgis/projected_crs.py": "00cae9fdacdf318f3d4af4c12273d2e8ef780e55422e60e8c7489e453e564622",
    "tests/test_coordinate_extent.py": "6ea504612ed11d1b33a6a3ad43f8b4620dd7f882329e92b9a16ab0f72c240975",
    "smartgis/vector.py": DIGESTS["smartgis/vector.py"],
}
CODES = (3857, 3395, 3832, *range(4491, 4555), *range(32601, 32661), *range(32701, 32761))
Point = tuple[float, float]


def checked(name: str, raw: bytes) -> str:
    if hashlib.sha256(raw).hexdigest() != HASHES[name]:
        raise ValueError(f"归档摘要不符 {name}")
    return raw.decode("utf8")


def probes(code: int) -> tuple[Point, Point]:
    crs = CRS.from_epsg(code)
    area = crs.area_of_use
    assert area is not None
    lon = (area.west + area.east) / 2 if area.west < area.east else 179.0
    forward = Transformer.from_crs(crs.geodetic_crs, crs, always_xy=True, allow_ballpark=False)
    # Use unambiguous interior and exterior positions, not a tolerance near the edge.
    return (
        forward.transform(lon, (area.south + area.north) / 2, errcheck=True),
        forward.transform(lon, area.north + 1, errcheck=True),
    )


def check_point(code: int, east: float, north: float) -> bool:
    result = execute("data.check", {}, [layer("位置", "Point", [[east, north]], code)])
    assert not result.error
    (row,) = result.result["layers"]
    assert row["crs"] == code and row["count"] == 1
    if row["issues"]:
        assert row["issues"] in (["crs"], ["web_extent"]), row
        return False
    assert row["bounds"] == [east, north, east, north]
    return True


def prepare(read: Callable[[str], bytes]) -> str:
    source = {name: checked(name, read(name)) for name in HASHES}
    return "\n\n".join(
        [
            """import shapely as sh
from pyproj import CRS,Transformer
from replay_registered import CODES, probes, check_point

class _OutsideArea(ValueError):
    pass""",
            *select(source["core/sg_crs/projected.py"], ("inside_area",)),
            *select(source["smartgis/projected_crs.py"], ("area_inverse",)),
            *select(source["smartgis/vector.py"], ("_check_area",)),
            *select(source["tests/test_coordinate_extent.py"], ("LIMIT", "NORTH", "OUTSIDE")),
            """def archived(code, point):
    crs=CRS.from_epsg(code)
    try:
        _check_area(sh.Point(*point),crs,area_inverse(crs),"源",1)
    except _OutsideArea:
        return False
    return True

@pytest.mark.parametrize("code", CODES)
def test_registered_extent(code):
    for point,expected in zip(probes(code),[True,False],strict=True):
        assert archived(code,point)==expected
        assert check_point(code,*point)==expected

@pytest.mark.parametrize("sign", [-1,1])
def test_exact_edge_and_pacific_wrap(sign):
    assert LIMIT<OUTSIDE
    for code in (3857,3395):
        for east,expected in [(LIMIT,True),(OUTSIDE,False)]:
            point=(sign*east,NORTH)
            assert archived(code,point)==expected
            assert check_point(code,*point)==expected

    x,y=Transformer.from_crs(4326,3832,always_xy=True).transform(sign*179,10)
    assert archived(3832,(x,y)) and check_point(3832,x,y)
    # Question 8. A wrapped inverse may fall back inside the registered area.
    assert archived(3832,(sign*OUTSIDE,NORTH))
    assert not check_point(3832,sign*OUTSIDE,NORTH)
""",
        ]
    )
