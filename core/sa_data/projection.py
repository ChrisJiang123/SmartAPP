"""Derive a projected point table from one declared vector source."""

from collections.abc import Callable

from sa_crs.points import EN, project_points, projected_code
from sa_crs.zones import candidate
from sa_spec import zh
from sa_spec.models import File, GeographicQuery, Issue, ProjectionQuery, Reply, Strict, WebQuery

from sa_data.parcels import Layer, parse


def _input(
    files: list[File], step: Callable[[int], None], *, web: bool = False
) -> tuple[Layer, list[EN]]:
    if len(files) != 1:
        raise Issue("points")
    step(0)
    layer = parse(files[0])
    if layer.assumed:
        raise Issue("web_datum" if web else "datum")
    if any(g.geom_type != "Point" for g in layer.items):
        raise Issue("points")
    if len(set(layer.keys)) != len(layer.keys):
        raise Issue("point_id")
    step(1)
    return layer, [EN(east=g.x, north=g.y) for g in layer.items]


def suggest(_: Strict, files: list[File], step: Callable[[int], None]) -> Reply:
    layer, source = _input(files, step)
    coordinates, _error = project_points(layer.code, 4490, source)
    return Reply(
        outcome="unchanged",
        result={"meridian": candidate(coordinates), "count": len(source), "sourceCrs": layer.code},
    )


def project(
    q: ProjectionQuery | GeographicQuery | WebQuery, files: list[File], step: Callable[[int], None]
) -> Reply:
    layer, source = _input(files, step, web=isinstance(q, WebQuery))
    target = projected_code(q.meridian, q.prefix) if isinstance(q, ProjectionQuery) else q.target
    step(2)
    points, error = project_points(layer.code, target, source)
    rows = [
        {"id": key, "east": p.east, "north": p.north} for key, p in zip(layer.keys, points, strict=True)
    ]
    return Reply(
        outcome="changed",
        result={
            "analysis": "projection",
            "query": q.model_dump(),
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
            *([zh.WEB_NOTE] if isinstance(q, WebQuery) else []),
        ],
    )
