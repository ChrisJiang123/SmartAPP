"""Recount source pixel centres from the point side of the spatial join."""

import math

import numpy as np
import shapely as sh  # type: ignore[import-untyped]
from numpy.typing import NDArray
from sa_spec.models import Issue, Json
from shapely.geometry import mapping  # type: ignore[import-untyped]

from sa_data.zonal import Zonal, _areas, _summary


def match(row: Json, expected: Json) -> None:
    if row.keys() != expected.keys() or any(
        type(row[k]) is not type(v) or row[k] != v for k, v in expected.items()
    ):
        raise Issue("zonal_balance")


class ZoneReview:
    def __init__(self, zones: Zonal):
        self.keys = tuple(zones.keys)
        self.shapes = tuple(zones.shapes)
        self.tree = zones.index
        self.frame = zones.frame
        self.x = zones.x
        self.y = zones.y
        self.pixel = zones.grid.dx * zones.grid.dy
        self.counts = np.zeros_like(zones.counts)
        self.shared = np.zeros_like(zones.shared)
        self.centres = np.zeros_like(zones.centres)

    def add(
        self,
        tile: tuple[slice, slice],
        classes: NDArray[np.uint8],
        left: NDArray[np.bool_],
        right: NDArray[np.bool_],
    ) -> None:
        ys = self.y[tile[0]]
        xs = self.x[tile[1]]
        status = classes.copy()
        status[~left & right] = 3
        status[left & ~right] = 4
        status[~left & ~right] = 5
        # Limit temporary point objects and the spatial join to a strip.
        # Query all touching polygons, then resolve boundary ties by sorted id.
        for start in range(0, len(ys), 16):
            block = ys[start : start + 16]
            ix, owner = self.tree.query(
                sh.points(np.tile(xs, len(block)), np.repeat(block, len(xs))), predicate="intersects"
            )
            missing = len(self.keys) + 1
            owners = np.full(len(block) * len(xs), missing, dtype=np.int64)
            np.minimum.at(owners, ix, owner + 1)
            owners[owners == missing] = 0
            self.centres[owner + 1] = True
            shared = np.bincount(ix, minlength=len(owners)) > 1
            np.add.at(self.shared, owners[shared], 1)
            np.add.at(self.counts, (owners, status[start : start + 16].ravel()), 1)

    def verify(self, part: Json | None) -> None:
        try:
            if part is None or set(part) != {
                "partial",
                "inside",
                "rows",
                "parcels",
                "outside",
                "shared",
                "changed",
                "unobserved",
            }:
                raise Issue("zonal_balance")
            self._check(part)
        except (
            KeyError,
            IndexError,
            AttributeError,
            ValueError,
            TypeError,
            sh.errors.GEOSException,
        ) as exc:
            raise Issue("zonal_balance") from exc

    def _check(self, part: Json) -> None:
        shared = int(self.shared.sum())
        match(part["outside"], _summary(self.counts[0].tolist(), self.pixel, 0))
        rows = part["rows"]
        maps = iter(part["parcels"])
        if len(rows) != len(self.keys):
            raise Issue("zonal_balance")
        for i, (key, poly, row) in enumerate(zip(self.keys, self.shapes, rows, strict=True), 1):
            r = _summary(self.counts[i].tolist(), self.pixel, int(self.shared[i]))
            whole = self.frame.covers(poly)
            geom = poly if whole else self.frame.intersection(poly)
            area = float(geom.area)
            r.update(
                _areas(float(poly.area), area, "full" if whole else "partial" if area else "outside")
            )
            if area:
                if geom.geom_type == "GeometryCollection":
                    geom = sh.union_all([g for g in geom.geoms if g.area > 0])
                match(next(maps, {}), {"id": key, "geometry": mapping(geom)})
            status = "outside_grid"
            if area:
                status = "no_center"
            if self.centres[i]:
                status = "shared_only"
            if r["pixels"]:
                status = "no_valid"
            if r["valid"]:
                status = "observed"
            match(row, {**r, "status": status, "id": key})
        if any(True for _ in maps):
            raise Issue("zonal_balance")
        total = _summary(self.counts[1:].sum(axis=0).tolist(), self.pixel, shared)
        extent = {r["extent"] for r in rows}
        total.update(
            _areas(
                math.fsum(r["parcelArea"] for r in rows),
                math.fsum(r["gridArea"] for r in rows),
                next(iter(extent)) if len(extent) == 1 else "partial",
            )
        )
        match(part["inside"], total)
        numbers = {
            "partial": sum(r["extent"] == "partial" for r in rows),
            "unobserved": sum(not r["valid"] for r in rows),
            "shared": shared,
            "changed": total["changed"],
        }
        match({k: part[k] for k in numbers}, numbers)
