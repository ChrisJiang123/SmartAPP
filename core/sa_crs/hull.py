"""Classify check points against the 3D convex hull of the source controls."""

from itertools import combinations
from math import gcd

import numpy as np
from numpy.typing import NDArray

type Point = tuple[int, int, int]
type Face = tuple[int, int, int]
type Plane = tuple[Point, int]


def integers(rows: NDArray[np.float64]) -> list[Point]:
    # Every binary64 coordinate has a power-of-two denominator. Scaling by their
    # maximum preserves all orientation signs, even at a one-ulp separation.
    ratios = [float(value).as_integer_ratio() for value in rows.flat]
    scale = max(d for _, d in ratios)
    v = [n * (scale // d) for n, d in ratios]
    return list(zip(v[::3], v[1::3], v[2::3], strict=True))


def dot(u: Point, v: Point) -> int:
    return u[0] * v[0] + u[1] * v[1] + u[2] * v[2]


def difference(u: Point, v: Point) -> Point:
    return u[0] - v[0], u[1] - v[1], u[2] - v[2]


def normal(a: Point, b: Point, c: Point) -> Point:
    i, j, k = difference(b, a)
    l, m, n = difference(c, a)
    return j * n - k * m, k * l - i * n, i * m - j * l


def edges(f: Face) -> tuple[tuple[int, int], ...]:
    a, b, c = f
    return (a, b), (b, c), (c, a)


type Vertex = tuple[Point, int, int]


def faces(p: list[Point]) -> dict[Vertex, set[Vertex]]:
    """Construct an outward oriented triangulation and retain its supporting planes."""
    ids = range(len(p))
    a, b = min(ids, key=p.__getitem__), max(ids, key=p.__getitem__)
    c = max(ids, key=lambda i: sum(t * t for t in normal(p[a], p[b], p[i])))
    base = normal(p[a], p[b], p[c])
    d = max(ids, key=lambda i: abs(dot(base, difference(p[i], p[a]))))
    if dot(base, difference(p[d], p[a])) == 0:
        return {}

    boundary: dict[Face, Plane] = {}
    owner: dict[tuple[int, int], Face] = {}
    pending: dict[Face, list[int]] = {}

    def add(new: list[Face], candidates: list[int]) -> None:
        for f in new:
            x, y, z = f
            n = normal(p[x], p[y], p[z])
            limit = dot(n, p[x])
            boundary[f] = (n, limit)
            for edge in edges(f):
                owner[edge] = f
            remaining = []
            for i in candidates:
                if dot(n, p[i]) > limit:
                    pending.setdefault(f, []).append(i)
                else:
                    remaining.append(i)
            candidates = remaining

    seed = [a, b, c, d]
    initial = []
    for x, y, z in combinations(seed, 3):
        n = normal(p[x], p[y], p[z])
        initial.append((x, z, y) if any(dot(n, difference(p[i], p[x])) > 0 for i in seed) else (x, y, z))
    add(initial, list(ids))
    while pending:
        start = next(iter(pending))
        outward, _ = boundary[start]
        peak = max(pending[start], key=lambda i: dot(outward, p[i]))
        # Visible faces form a connected patch. Its oriented rim is also
        # the boundary of the new triangles incident to the peak.
        visible = {start}
        stack = [start]
        new = []
        while stack:
            for u, v in edges(stack.pop()):
                other = owner[v, u]
                if other in visible:
                    continue
                n, limit = boundary[other]
                if dot(n, p[peak]) > limit:
                    visible.add(other)
                    stack.append(other)
                else:
                    new.append((u, v, peak))
        candidates = []
        for f in visible:
            candidates.extend(pending.pop(f, []))
            del boundary[f]
            for edge in edges(f):
                del owner[edge]
        add(new, candidates)
    # A supporting plane becomes one vertex of the polar polytope relative
    # to the seed centroid. Merge coplanar triangles before walking its edges.
    vertices: dict[Face, Vertex] = {}
    graph: dict[Vertex, set[Vertex]] = {}
    for face, (n, limit) in boundary.items():
        g = gcd(*n)
        unit = n[0] // g, n[1] // g, n[2] // g
        offset = limit // g
        denominator = 4 * offset - sum(dot(unit, p[i]) for i in seed)
        vertices[face] = unit, offset, denominator
    for face, vertex in vertices.items():
        adjacent = graph.setdefault(vertex, set())
        for u, v in edges(face):
            neighbor = vertices[owner[v, u]]
            if neighbor != vertex:
                adjacent.add(neighbor)
    return graph


def classify(points: NDArray[np.float64], controls: int) -> list[str]:
    coords = integers(points)
    hull = faces(coords[:controls])
    if not hull:
        return ["flat"] * (len(coords) - controls)

    # The normalized plane offset is linear on the polar polytope up to a
    # constant. A maximum over adjacent vertices is therefore global. Use
    # positive denominators and cross multiplication for exact comparisons.
    vertex = next(iter(hull))
    result = []
    for point in coords[controls:]:
        side = dot(vertex[0], point) - vertex[1]
        while side <= 0:
            for candidate in hull[vertex]:
                value = dot(candidate[0], point) - candidate[1]
                if value * vertex[2] > side * candidate[2]:
                    vertex, side = candidate, value
                    break
            else:
                break
        result.append("outside" if side > 0 else "boundary" if side == 0 else "inside")
    return result
