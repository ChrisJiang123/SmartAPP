from math import floor, isfinite

from pyproj import CRS, Transformer
from sa_spec.models import Issue


def to_geo(code: int) -> int:
    if code == 4490 or 4513 <= code <= 4554:
        return 4490
    if code == 4326 or 32601 <= code <= 32660 or 32701 <= code <= 32760:
        return 4326
    raise Issue("crs")


def target(codes: list[int], east: float, north: float) -> int:
    if len({to_geo(c) for c in codes}) != 1:
        raise Issue("crs")
    projections = [c for c in codes if c not in (4490, 4326)]
    if projections:
        return projections[0]
    if codes[0] == 4490:
        zone = round(east / 3)
        if not 25 <= zone <= 45:
            raise Issue("crs")
        return 4534 + zone - 25
    if not (-80 <= north <= 84 and -180 <= east <= 180):
        raise Issue("crs")
    return (32600 if north >= 0 else 32700) + min(60, floor((east + 180) / 6) + 1)


class OutOfExtent(Issue):
    def __init__(self, index: int):
        super().__init__("crs")
        self.index = index


def check_locations(code: int, east: list[float], north: list[float]) -> None:
    # Corners of a projected bounding box may lie outside the strip even when all points are inside it.
    if not east or len(east) != len(north):
        raise Issue("crs")
    geo = to_geo(code)
    area = CRS.from_epsg(code).area_of_use
    if area is None:
        raise Issue("crs")
    if code != geo:
        back = Transformer.from_crs(code, geo, always_xy=True, allow_ballpark=False)
        east, north = back.transform(east, north, errcheck=True)
    for index, (lon, lat) in enumerate(zip(east, north, strict=True)):
        if not (area.west <= lon <= area.east and area.south <= lat <= area.north):
            raise OutOfExtent(index)


def check_extent(code: int, bounds: tuple[float, ...]) -> None:
    crs = CRS.from_epsg(code)
    area = crs.area_of_use
    if area is None or not all(isfinite(v) for v in bounds):
        raise Issue("crs")
    back = Transformer.from_crs(code, to_geo(code), always_xy=True)
    for e in bounds[::2]:
        for n in bounds[1::2]:
            lon, lat = back.transform(e, n, errcheck=True)
            if not (area.west <= lon <= area.east and area.south <= lat <= area.north):
                raise Issue("crs")
