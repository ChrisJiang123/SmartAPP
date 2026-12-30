from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from math import floor, isfinite, pi

from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from sa_spec import zh
from sa_spec.models import DetailedIssue, Issue, is_utm


@dataclass(slots=True)
class _ExtentLookups:
    definitions: dict[int, CRS] = field(default_factory=dict)
    inverses: dict[tuple[int, int, bool], Transformer] = field(default_factory=dict)


_current: ContextVar[_ExtentLookups | None] = ContextVar("extent_lookups", default=None)


@contextmanager
def extent_scope() -> Iterator[None]:
    """Reuse only projection setup during one synchronous command, never its inputs."""
    token = _current.set(_ExtentLookups())
    try:
        yield
    finally:
        _current.reset(token)


def _area_crs(code: int) -> CRS:
    scope = _current.get()
    if scope is None:
        return CRS.from_epsg(code)
    if code not in scope.definitions:
        scope.definitions[code] = CRS.from_epsg(code)
    return scope.definitions[code]


def _area_inverse(code: int, geo: int, *, forbid_ballpark: bool) -> Transformer:
    scope = _current.get()
    key = (code, geo, forbid_ballpark)
    if scope is not None and key in scope.inverses:
        return scope.inverses[key]
    if forbid_ballpark:
        back = Transformer.from_crs(code, geo, always_xy=True, allow_ballpark=False)
    else:
        back = Transformer.from_crs(code, geo, always_xy=True)
    if scope is not None:
        scope.inverses[key] = back
    return back


def to_geo(code: int) -> int:
    if 4490 <= code <= 4554:
        return 4490
    if code in (4326, 3857) or is_utm(code):
        return 4326
    raise Issue("crs")


# Additional Mercator grids in the vector archive. Do not expand raster or survey inputs.
VECTOR_MERCATOR = frozenset({3395, 3832})


def vector_base(code: int) -> int:
    if code in VECTOR_MERCATOR:
        return 4326
    return to_geo(code)


def require_zonal_projection(code: int) -> None:
    if to_geo(code) == code:
        raise Issue("zonal_projection")


def require_transform(source: int, target: int) -> None:
    if source != target:
        try:
            Transformer.from_crs(source, target, always_xy=True, allow_ballpark=False)
        except (ProjError, ValueError) as exc:
            raise Issue("transform_missing") from exc


def expected_prefix(code: int) -> int | None:
    if 4491 <= code <= 4501:
        return 13 + code - 4491
    if 4502 <= code <= 4512:
        return 0
    if 4513 <= code <= 4533:
        return code - 4513 + 25
    if 4534 <= code <= 4554:
        return 0
    return None


def target(codes: list[int], east: float, north: float) -> int:
    if len({to_geo(c) for c in codes}) != 1:
        raise Issue("crs")
    projections = [c for c in codes if c not in (4490, 4326, 3857)]
    if projections:
        return projections[0]
    if codes[0] == 4490:
        zone = round(east / 3)
        if not 25 <= zone <= 45:
            raise Issue("crs")
        return 4534 + zone - 25
    if codes[0] == 3857:
        check_locations(3857, [east], [north])
        east, north = Transformer.from_crs(3857, 4326, always_xy=True).transform(
            east, north, errcheck=True
        )
    if not (-80 <= north <= 84 and -180 <= east <= 180):
        raise Issue("crs")
    return (32600 if north >= 0 else 32700) + min(60, floor((east + 180) / 6) + 1)


class OutsideArea(Issue):
    def __init__(self) -> None:
        super().__init__("crs")


class MercatorEasting(OutsideArea):
    """The inverse may fold the easting back into an otherwise valid longitude."""


class OutOfExtent(OutsideArea):
    def __init__(self, index: int):
        super().__init__()
        self.index = index


Bounds = tuple[float, float, float, float]


def inside_area(bounds: Bounds, lon: float, lat: float) -> bool:
    west, south, east, north = bounds
    # NaN would otherwise select the antimeridian branch and accept half a world.
    if not (
        -180 <= west <= 180
        and -180 <= east <= 180
        and -180 <= lon <= 180
        and -90 <= south <= lat <= north <= 90
    ):
        return False
    return west <= lon <= east if west <= east else lon >= west or lon <= east


def _locations(
    code: int, east: list[float], north: list[float], *, strict: bool, vector: bool = False
) -> tuple[list[float], list[float], Bounds]:
    # Corners of a projected bounding box may lie outside the strip even when all points are inside it.
    if not east or len(east) != len(north):
        raise Issue("crs")
    geo = vector_base(code) if vector else to_geo(code)
    crs = _area_crs(code)
    if code == 3857 or code in VECTOR_MERCATOR:
        if crs.ellipsoid is None:
            raise Issue("crs")
        limit = crs.ellipsoid.semi_major_metre * pi
        if any(abs(x) > limit for x in east):
            if code in VECTOR_MERCATOR:
                raise MercatorEasting()
            raise Issue("web_extent")
    area = crs.area_of_use
    if area is None:
        raise Issue("crs")
    if code != geo:
        back = _area_inverse(code, geo, forbid_ballpark=True)
        east, north = back.transform(east, north, errcheck=strict)
    return east, north, (area.west, area.south, area.east, area.north)


def invalid_locations(code: int, east: list[float], north: list[float]) -> set[int]:
    # Preserve indices, including non-finite inverse results, for the survey error report.
    x, y, bounds = _locations(code, east, north, strict=False)
    return {
        i for i, (lon, lat) in enumerate(zip(x, y, strict=True)) if not inside_area(bounds, lon, lat)
    }


def check_locations(
    code: int, east: list[float], north: list[float], *, vector: bool = False
) -> tuple[list[float], list[float]]:
    east, north, bounds = _locations(code, east, north, strict=True, vector=vector)
    for index, (lon, lat) in enumerate(zip(east, north, strict=True)):
        if not inside_area(bounds, lon, lat):
            raise OutOfExtent(index)
    return east, north


def _registered_number(value: object) -> float:
    # A string or bool in a numeric definition must not authorize a grid by coercion.
    if not isinstance(value, (float, int)) or isinstance(value, bool) or not isfinite(value):
        raise Issue("grid")
    return value


@dataclass(frozen=True, slots=True, kw_only=True)
class GridOrigin:
    central_meridian_deg: float
    false_easting_m: float


class GridRangeError(ValueError):
    """Eastings are non-finite or unordered."""


class GridDefinitionError(ValueError):
    """Missing origin or wrong registered parameters for the declared code."""


class GridZoneError(ValueError):
    def __init__(self, prefix: int):
        super().__init__(prefix)
        self.prefix = prefix


def check_grid(
    epsg: int,
    *,
    west_e: float,
    east_e: float,
    origin: GridOrigin | None,
    include_six_degree: bool = False,
) -> None:
    """N3 covers three-degree grids. Raster preflight also checks six-degree grids."""
    if not (isfinite(west_e) and isfinite(east_e) and west_e < east_e):
        raise GridRangeError
    prefix = expected_prefix(epsg)
    if prefix is None or (epsg < 4513 and not include_six_degree):
        return
    width = 6 if epsg < 4513 else 3
    first = 4491 if epsg <= 4501 else 4502 if epsg <= 4512 else 4513 if epsg <= 4533 else 4534
    if origin != GridOrigin(
        central_meridian_deg=75 + (epsg - first) * width, false_easting_m=prefix * 1_000_000 + 500_000
    ):
        raise GridDefinitionError
    if not prefix * 1_000_000 <= west_e < east_e < (prefix + 1) * 1_000_000:
        raise GridZoneError(prefix)


def raster_parameters(code: int) -> dict[str, float]:
    """Read the EPSG operation used by the supported transverse Mercator grids."""
    units = {"8801": "degree", "8802": "degree", "8805": "unity", "8806": "metre", "8807": "metre"}
    try:
        op = _area_crs(code).coordinate_operation
        if op is None:
            raise Issue("grid")
        values: dict[str, float] = {}
        for param in op.params:
            if param.code not in units:
                continue
            if param.auth_name != "EPSG" or param.unit_name != units[param.code] or param.code in values:
                raise Issue("grid")
            values[param.code] = _registered_number(param.value)
        if values.keys() != units.keys():
            raise Issue("grid")
        return values
    except (Issue, ProjError) as exc:
        raise DetailedIssue("grid", zh.RASTER_REGISTRY.format(code=code)) from exc


def check_grid_range(crs: CRS, code: int, west: float, east: float) -> None:
    """Validate the projected raster extent against its registered origin."""
    if code in (4490, 4326):
        raise DetailedIssue("grid", zh.RASTER_PROJECTION.format(code=code))
    if not isfinite(west) or not isfinite(east) or not west < east:
        raise DetailedIssue("grid", zh.RASTER_EAST)
    prefix = expected_prefix(code)
    if prefix is None:
        return
    # EPSG parameters 8802/8806, also checked by the archived three-degree reader.
    op = crs.coordinate_operation
    if op is None:
        raise Issue("grid")
    units = {"8802": "degree", "8806": "metre"}
    entries = []
    for p in op.params:
        if p.code not in units:
            continue
        if getattr(p, "auth_name", None) != "EPSG" or getattr(p, "unit_name", None) != units[p.code]:
            raise Issue("grid")
        entries.append((p.code, _registered_number(p.value)))
    values = dict(entries)
    if len(entries) != 2 or values.keys() != units.keys():
        raise Issue("grid")
    origin = GridOrigin(central_meridian_deg=values["8802"], false_easting_m=values["8806"])
    try:
        check_grid(code, west_e=west, east_e=east, origin=origin, include_six_degree=True)
    except GridDefinitionError as exc:
        raise Issue("grid") from exc
    except GridZoneError as exc:
        template = zh.RASTER_PREFIX if exc.prefix else zh.RASTER_NO_PREFIX
        raise DetailedIssue("grid", template.format(code=code, prefix=exc.prefix)) from exc


def check_extent(code: int, bounds: tuple[float, ...], *, raster: bool = False) -> None:
    crs = _area_crs(code)
    if raster:
        check_grid_range(crs, code, bounds[0], bounds[2])
        if not (isfinite(bounds[1]) and isfinite(bounds[3]) and bounds[1] < bounds[3]):
            raise DetailedIssue("grid", zh.RASTER_NORTH)
    if code == 3857:
        check_locations(code, list(bounds[::2]), list(bounds[1::2]))
        return
    area = crs.area_of_use
    if area is None or not all(isfinite(v) for v in bounds):
        raise Issue("crs")
    back = _area_inverse(code, to_geo(code), forbid_ballpark=False)
    for e in bounds[::2]:
        for n in bounds[1::2]:
            lon, lat = back.transform(e, n, errcheck=True)
            if not inside_area((area.west, area.south, area.east, area.north), lon, lat):
                raise OutsideArea()
