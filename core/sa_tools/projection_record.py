"""Validate the coordinate table before display, lookup and export."""

from sa_spec.models import (
    CustomQuery,
    GeographicQuery,
    Issue,
    Json,
    ProjectionQuery,
    UtmQuery,
    WebQuery,
    is_utm,
)

from sa_tools.stored_json import stored_number


def check_legacy_crs(result: Json) -> None:
    # Run only for pre-receipt maps. Use the original grid definition,
    # never try multiple interpretations of the coordinates.
    from pyproj import CRS
    from pyproj.exceptions import ProjError
    from sa_crs.custom import custom_crs
    from sa_crs.plane import to_geo
    from sa_crs.points import projected_code

    query = result["query"]
    source = result.get("sourceCrs")
    code = result["crs"]
    if type(source) is not int or ("customWkt" in result) != (code is None):
        raise Issue("integrity")
    try:
        if code is None:
            wkt = result["customWkt"]
            local = CustomQuery.model_validate(query)
            if to_geo(source) != 4490 or not isinstance(wkt, str) or not wkt.strip():
                raise Issue("integrity")
            if not custom_crs(local).equals(CRS.from_wkt(wkt)):
                raise Issue("integrity")
        elif "meridian" in query:
            grid = ProjectionQuery.model_validate(query)
            if (
                to_geo(source) != 4490
                or projected_code(grid.meridian, grid.prefix, grid.width or 3) != code
            ):
                raise Issue("integrity")
        elif type(query.get("target")) is not int or query["target"] != code:
            raise Issue("integrity")
        elif code == 4490:
            GeographicQuery.model_validate(query)
            if to_geo(source) != 4490:
                raise Issue("integrity")
        elif is_utm(source) or is_utm(code):
            UtmQuery.model_validate(query)
            if source != 4326 and not is_utm(source):
                raise Issue("integrity")
        else:
            WebQuery.model_validate(query)
            if source not in (4326, 3857):
                raise Issue("integrity")
    except (ValueError, TypeError, OverflowError, Issue, ProjError) as exc:
        raise Issue("integrity") from exc


def check_projection(result: Json) -> None:
    query, rows = result.get("query"), result.get("rows")
    if not isinstance(query, dict) or not isinstance(rows, list) or not rows:
        raise Issue("integrity")
    if type(result.get("count")) is not int or result["count"] != len(rows):
        raise Issue("integrity")
    if "crs" not in result or stored_number(result, "roundtripMm") < 0:
        raise Issue("integrity")
    code = result["crs"]
    if code is not None and type(code) is not int:
        raise Issue("integrity")
    angular = code in (4326, 4490)
    if "unit" not in result:
        # The initial projection output (0.0.5) supported only CGCS2000
        # three-degree strips, before geographic output was introduced.
        if not (
            code is not None
            and 4513 <= code <= 4554
            and query.get("width") is None
            and type(query.get("meridian")) is int
            and type(query.get("prefix")) is bool
        ):
            raise Issue("integrity")
    elif result["unit"] != ("degree" if angular else "m"):
        raise Issue("integrity")

    names: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            raise Issue("integrity")
        name = row.get("id")
        if not isinstance(name, str) or not name or name in names:
            raise Issue("integrity")
        names.add(name)
        east, north = stored_number(row, "east"), stored_number(row, "north")
        if angular and (abs(east) > 180 or abs(north) > 90):
            raise Issue("integrity")
