"""Derive a projected point table from one declared vector source."""

from collections.abc import Callable

from sa_crs.points import EN, project_points, projected_code
from sa_spec import zh
from sa_spec.models import File, Issue, ProjectionQuery, Reply

from sa_data.parcels import parse


def project(q: ProjectionQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    if len(files) != 1:
        raise Issue("points")
    step(0)
    layer = parse(files[0])
    if layer.assumed:
        raise Issue("datum")
    if any(g.geom_type != "Point" for g in layer.items):
        raise Issue("points")
    if len(set(layer.keys)) != len(layer.keys):
        raise Issue("point_id")
    step(1)
    target = projected_code(q.meridian, q.prefix)
    source = [EN(east=g.x, north=g.y) for g in layer.items]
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
            "crs": target,
            "roundtripMm": error,
            "rows": rows,
            "count": len(rows),
            "mode": "explore",
        },
        notices=[zh.CRS_PATH.format(source=layer.code, target=target), zh.ROUNDTRIP_NOTE],
    )
