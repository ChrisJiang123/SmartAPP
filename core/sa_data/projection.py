"""Derive a projected point table from one declared vector source."""

from collections.abc import Callable

from sa_crs.custom import local_points, surface_parameters
from sa_crs.guide import point_candidate, utm_candidate
from sa_crs.plane import to_geo
from sa_crs.points import EN, project_points, projected_code, projection_parameters
from sa_crs.zones import candidate
from sa_spec import zh
from sa_spec.models import (
    CustomQuery,
    DetailedIssue,
    File,
    GeographicQuery,
    Issue,
    ProjectionQuery,
    Reply,
    Strict,
    StripAdvice,
    UtmQuery,
    WebQuery,
    is_utm,
)

from sa_data.parcels import Layer, parse


def _input(
    files: list[File], step: Callable[[int], None], *, missing: str = "datum"
) -> tuple[Layer, list[EN]]:
    if len(files) != 1:
        raise Issue("points")
    step(0)
    layer = parse(files[0], parcel=False)
    if layer.assumed:
        raise Issue(missing)
    if any(g.geom_type != "Point" for g in layer.items):
        raise Issue("points")
    if conflict := layer.conflict():
        raise DetailedIssue("point_id", conflict)
    return layer, [EN(east=g.x, north=g.y) for g in layer.items]


def _origin(layer: Layer) -> dict[str, bool]:
    return {"siteExample": True, "demo": True} if layer.site_example else {}


def recommend(_: Strict, files: list[File], step: Callable[[int], None]) -> Reply:
    layer, points = _input(files, step)
    base = to_geo(layer.code)
    geographic, _error = project_points(
        layer.code, base, points, utm=is_utm(layer.code), progress=lambda n: step(1) if n == 1 else None
    )
    east = [p.east for p in geographic]
    north = [p.north for p in geographic]
    bounds = [min(east), min(north), max(east), max(north)]
    candidate_info = None if layer.code == 3857 else point_candidate(base, bounds)
    options: list[int] = []
    if candidate_info:
        code = candidate_info["epsg"]
        options.append(code)
        reason = zh.ADVICE_FOUND.format(source=layer.code, count=len(points), **candidate_info)
        if base == 4490:
            meridian, _prefix = projection_parameters(code)
            with_prefix = projected_code(meridian, True)
            options.append(with_prefix)
            reason += zh.ADVICE_PREFIX.format(code=with_prefix)
    elif layer.code == 3857:
        reason = zh.ADVICE_WEB
    else:
        reason = zh.ADVICE_UNCERTAIN.format(source=layer.code, count=len(points))
    step(2)
    return Reply(
        outcome="unchanged",
        result={
            **_origin(layer),
            "count": len(points),
            "sourceCrs": layer.code,
            "geographic": base,
            "bounds": bounds,
            "candidate": candidate_info,
            "options": options,
            "reason": reason,
        },
        notices=layer.notes(),
    )


def suggest(q: StripAdvice, files: list[File], step: Callable[[int], None]) -> Reply:
    layer, source = _input(files, step)
    coordinates, _error = project_points(layer.code, 4490, source, progress=step)
    return Reply(
        outcome="unchanged",
        result={
            **_origin(layer),
            "meridian": candidate(coordinates, width=q.width),
            "count": len(source),
            "sourceCrs": layer.code,
        },
        notices=layer.notes(),
    )


def suggest_utm(_: Strict, files: list[File], step: Callable[[int], None]) -> Reply:
    layer, points = _input(files, step, missing="utm_datum")
    geographic, _error = project_points(layer.code, 4326, points, utm=True, progress=step)
    east, north = [p.east for p in geographic], [p.north for p in geographic]
    bounds = [min(east), min(north), max(east), max(north)]
    return Reply(
        outcome="unchanged",
        result={
            **_origin(layer),
            "candidate": utm_candidate(bounds),
            "sourceCrs": layer.code,
            "count": len(points),
            "bounds": bounds,
        },
        notices=layer.notes(),
    )


def custom(q: CustomQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    layer, source = _input(files, step)
    points, error, wkt = local_points(layer.code, source, q, progress=step)
    surface = surface_parameters(q)
    if surface:
        note = zh.CUSTOM_SURFACE.format(
            source=layer.code,
            latitude=q.gaussian_latitude,
            height=q.gaussian_height,
            radius=surface[0],
            scale=surface[1],
        )
    elif q.scale_factor is not None:
        note = zh.CUSTOM_SCALE.format(source=layer.code, factor=q.scale_factor)
    else:
        note = zh.CUSTOM_PATH.format(source=layer.code)
    rows = [
        {"id": key, "east": p.east, "north": p.north} for key, p in zip(layer.keys, points, strict=True)
    ]
    return Reply(
        outcome="changed",
        result={
            **_origin(layer),
            "analysis": "projection",
            "query": q.model_dump(exclude_none=True),
            "sourceCrs": layer.code,
            "unit": "m",
            "crs": None,
            "customWkt": wkt,
            "roundtripMm": error,
            "rows": rows,
            "count": len(rows),
            "mode": "explore",
        },
        notices=[
            note,
            zh.ROUNDTRIP_NOTE,
            *layer.notes(),
        ],
    )


def project(
    q: ProjectionQuery | GeographicQuery | WebQuery | UtmQuery,
    files: list[File],
    step: Callable[[int], None],
) -> Reply:
    utm = isinstance(q, UtmQuery)
    missing = "utm_datum" if utm else "web_datum" if isinstance(q, WebQuery) else "datum"
    layer, source = _input(files, step, missing=missing)
    target = (
        projected_code(q.meridian, q.prefix, q.width or 3)
        if isinstance(q, ProjectionQuery)
        else q.target
    )
    points, error = project_points(layer.code, target, source, utm=utm, progress=step)
    rows = [
        {"id": key, "east": p.east, "north": p.north} for key, p in zip(layer.keys, points, strict=True)
    ]
    return Reply(
        outcome="changed",
        result={
            **_origin(layer),
            "analysis": "projection",
            "query": q.model_dump(exclude_none=True),
            **(
                {"returnCommand": "crs.utm" if utm else "crs.web"}
                if layer.code == target == 4326
                else {}
            ),
            "sourceCrs": layer.code,
            "unit": "degree" if target in (4490, 4326) else "m",
            "crs": target,
            "roundtripMm": error,
            "rows": rows,
            "count": len(rows),
            "mode": "explore",
        },
        notices=[
            (zh.GEO_PATH if target in (4490, 4326) else zh.CRS_PATH).format(
                source=layer.code, target=target
            ),
            zh.ROUNDTRIP_NOTE,
            *layer.notes(),
            *([zh.WEB_NOTE] if isinstance(q, WebQuery) else []),
        ],
    )
