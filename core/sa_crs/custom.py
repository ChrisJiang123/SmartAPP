"""Local CGCS2000 grid with explicit offsets and an auditable WKT2 definition."""

from collections.abc import Callable
from math import hypot, isfinite, radians, sin, ulp

from pyproj import CRS, Transformer
from pyproj.crs import ProjectedCRS
from pyproj.crs.coordinate_operation import TransverseMercatorConversion
from pyproj.enums import TransformDirection
from pyproj.exceptions import ProjError
from sa_spec.models import CustomQuery, Issue

from sa_crs.points import EN, project_points

# docs/spec/02-core-prd.md K02-03, numerical resolution only.
PLANAR_RESOLUTION_M = 0.1 / 1000


def surface_parameters(q: CustomQuery) -> tuple[float, float] | None:
    # NOAA NGS Real-Time GNSS User Guidelines v1.1, low distortion TM example.
    # Evaluate at the explicitly requested representative latitude on CGCS2000.
    if q.gaussian_height is None or q.gaussian_latitude is None:
        return None
    base = CRS.from_epsg(4490)
    area = base.area_of_use
    if area is None or not area.south <= q.gaussian_latitude <= area.north:
        raise Issue("custom_extent")
    ellipsoid = base.ellipsoid
    if ellipsoid is None:
        raise Issue("crs")
    a, b = ellipsoid.semi_major_metre, ellipsoid.semi_minor_metre
    e2 = 1 - (b / a) ** 2
    radius = b / (1 - e2 * sin(radians(q.gaussian_latitude)) ** 2)
    scale = 1 + q.gaussian_height / radius
    if not isfinite(scale) or scale <= 0:
        raise Issue("custom_height")
    return radius, scale


def custom_crs(q: CustomQuery) -> CRS:
    # Retain natural origin latitude and scale from the local EPSG definition.
    operation = CRS.from_epsg(4547).coordinate_operation
    if operation is None or operation.method_code != "9807":
        raise Issue("crs")
    fixed = {p.code: float(p.value) for p in operation.params}
    if not {"8801", "8805"} <= fixed.keys():
        raise Issue("crs")
    surface = surface_parameters(q)
    scale = q.scale_factor if q.scale_factor is not None else fixed["8805"]
    conversion = TransverseMercatorConversion(
        latitude_natural_origin=fixed["8801"],
        longitude_natural_origin=q.central,
        false_easting=q.false_east,
        false_northing=q.false_north,
        scale_factor_natural_origin=surface[1] if surface else scale,
    )
    return ProjectedCRS(
        conversion=conversion, name="CGCS2000 / Local TM", geodetic_crs=CRS.from_epsg(4490)
    )


def local_points(
    source: int, points: list[EN], q: CustomQuery, *, progress: Callable[[int], None] | None = None
) -> tuple[list[EN], float, str]:
    geographic, _ = project_points(source, 4490, points)
    try:
        base = CRS.from_epsg(4490)
        area = base.area_of_use
        geod = base.get_geod()
        if area is None or geod is None:
            raise Issue("crs")
        for p in geographic:
            if not (
                area.west <= p.east <= area.east
                and area.south <= p.north <= area.north
                and abs(p.east - q.central) <= 3 / 2
            ):
                raise Issue("custom_extent")
        if progress:
            progress(1)
        target = custom_crs(q)
        transform = Transformer.from_crs(source, target, always_xy=True, allow_ballpark=False)
        if progress:
            progress(2)
        output: list[EN] = []
        maximum = 0.0
        for point in points:
            e, n = transform.transform(point.east, point.north, errcheck=True)
            back_e, back_n = transform.transform(
                e, n, direction=TransformDirection.INVERSE, errcheck=True
            )
            if source == 4490:
                _, _, delta = geod.inv(point.east, point.north, back_e, back_n)
            else:
                delta = hypot(point.east - back_e, point.north - back_n)
            if not all(isfinite(v) for v in (e, n, delta)):
                raise Issue("crs")
            if max(ulp(e), ulp(n), delta) > PLANAR_RESOLUTION_M:
                raise Issue("custom_precision")
            output.append(EN(e, n))
            maximum = max(maximum, delta)
        return output, maximum * 1000, target.to_wkt()
    except Issue:
        raise
    except (ProjError, OverflowError, ValueError) as exc:
        raise Issue("crs") from exc
