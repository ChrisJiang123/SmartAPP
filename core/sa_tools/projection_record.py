"""Validate the coordinate table before display, lookup and export."""

from sa_spec.models import Issue, Json

from sa_tools.stored_json import stored_number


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
