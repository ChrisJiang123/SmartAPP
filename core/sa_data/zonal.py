"""Assign pixel centres to disjoint parcels, with deterministic ownership on boundaries."""

import numpy as np
import shapely as sh  # type: ignore[import-untyped]
from numpy.typing import NDArray
from pyproj.exceptions import ProjError
from sa_spec import zh
from sa_spec.models import DetailedIssue, File, Issue, Json
from shapely.geometry import mapping  # type: ignore[import-untyped]

from sa_data.formats import csv_bytes
from sa_data.ndvi import Grid
from sa_data.parcel_geometry import overlap
from sa_data.parcels import parse, project

FIELDS = ("stable", "increase", "decrease", "beforeInvalid", "afterInvalid", "bothInvalid")


class Zonal:
    def __init__(self, file: File, source: int | None, grid: Grid, width: int, height: int):
        layer = parse(file)
        self.gpkg = file.name.lower().endswith(".gpkg")
        if source is None:
            if not file.name.lower().endswith((".shp", ".gpkg")) or layer.assumed:
                raise Issue("zonal_source")
            source = layer.code
        self.source = source
        self.notes = layer.notes()
        if not layer.assumed and layer.code != source:
            raise Issue("source_conflict")
        if not all("Polygon" in g.geom_type for g in layer.items):
            raise Issue("zonal_input")
        layer.code = source
        if layer.generated:
            raise DetailedIssue(
                "zonal_id", zh.ZONAL_ID.format(name=layer.name, position=layer.generated[0])
            )
        if conflict := layer.conflict():
            raise DetailedIssue("duplicate", conflict)
        try:
            project([layer], grid.code)
        except ProjError as exc:
            raise Issue("crs") from exc
        if conflict := overlap(layer.items, layer.name):
            raise DetailedIssue("overlap", conflict)
        order = sorted(range(len(layer.keys)), key=layer.keys.__getitem__)
        self.keys = [layer.keys[i] for i in order]
        self.shapes = [layer.items[i] for i in order]
        self.index = sh.STRtree(self.shapes)
        self.frame = sh.box(*grid.extent)
        self.grid = grid
        self.x = grid.extent[0] + (np.arange(width) + 0.5) * grid.dx
        self.y = grid.extent[3] - (np.arange(height) + 0.5) * grid.dy
        if not (np.all(np.diff(self.x) > 0) and np.all(np.diff(self.y) < 0)):
            raise Issue("grid")
        self.counts = np.zeros((len(order) + 1, len(FIELDS)), dtype=np.int64)
        self.windows: list[tuple[int, int, int, int]] = []
        self.covered = 0
        self.centres = np.zeros(len(order) + 1, dtype=bool)
        self.shared = np.zeros(len(order) + 1, dtype=np.int64)

    def add(self, x: int, y: int, classes: NDArray[np.uint8], flags: NDArray[np.uint8]) -> None:
        if (
            classes.ndim != 2
            or classes.shape != flags.shape
            or classes.dtype != np.uint8
            or flags.dtype != np.uint8
        ):
            raise Issue("zonal_flags")
        h, w = classes.shape
        if (
            type(x) is not int
            or type(y) is not int
            or not 0 <= x < x + w <= len(self.x)
            or not 0 <= y < y + h <= len(self.y)
        ):
            raise Issue("zonal_window")
        # Adjacent half-open windows may be supplied in any order.
        if any(
            x < right and left < x + w and y < bottom and top < y + h
            for left, top, right, bottom in self.windows
        ):
            raise Issue("zonal_window")
        if np.any((flags > 3) | np.where(flags == 0, classes > 2, classes != 255)):
            raise Issue("zonal_flags")
        xs, ys = self.x[x : x + w], self.y[y : y + h]
        owners = np.zeros((h, w), dtype=np.int32)
        shared = np.zeros((h, w), dtype=bool)
        # Query a full window footprint even when the last strip is just one cell wide.
        dx, dy = self.grid.dx / 2, self.grid.dy / 2
        region = sh.box(xs[0] - dx, ys[-1] - dy, xs[-1] + dx, ys[0] + dy)
        for i in sorted(self.index.query(region)):
            poly = self.shapes[i]
            west, south, east, north = poly.bounds
            sx = slice(xs.searchsorted(west), xs.searchsorted(east, side="right"))
            sy = slice((-ys).searchsorted(-north), (-ys).searchsorted(-south, side="right"))
            if sx.start == sx.stop or sy.start == sy.stop:
                continue
            inside = sh.intersects_xy(poly, xs[None, sx], ys[sy, None])
            self.centres[i + 1] |= inside.any()
            local = owners[sy, sx]
            shared[sy, sx] |= inside & (local != 0)
            local[inside & (local == 0)] = i + 1
        category = np.where(flags == 0, classes, flags + 2)
        np.add.at(self.counts, (owners, category), 1)
        np.add.at(self.shared, owners[shared], 1)
        self.windows.append((x, y, x + w, y + h))
        self.covered += h * w

    def finish(self, stats: Json) -> Json:
        if self.covered != len(self.x) * len(self.y):
            raise Issue("zonal_incomplete")
        totals = self.counts.sum(axis=0)
        if (
            totals.tolist() != [stats[k] for k in FIELDS]
            or int(totals[:3].sum()) != stats["valid"]
            or int(totals[1:3].sum()) != stats["changed"]
            or int(totals[3:].sum()) != stats["invalid"]
            or self.shared[0]
            or (self.shared > self.counts.sum(axis=1)).any()
        ):
            raise Issue("zonal_balance")
        results = []
        parcels = []
        for i, key in enumerate(["", *self.keys]):
            row = dict(zip(FIELDS, self.counts[i].tolist(), strict=True))
            count = sum(row.values())
            valid = sum(row[k] for k in FIELDS[:3])
            changed = row["increase"] + row["decrease"]
            row.update(
                pixels=count,
                valid=valid,
                changed=changed,
                shared=int(self.shared[i]),
                area=changed * stats["pixelArea"],
            )
            if not i:
                outside = row
                continue
            poly = self.shapes[i - 1]
            clipped = self.frame.intersection(poly)
            overlap = float(clipped.area)
            if overlap:
                # A multipolygon may touch the grid along a line on a second island.
                if clipped.geom_type == "GeometryCollection":
                    clipped = sh.union_all([g for g in clipped.geoms if g.area > 0])
                parcels.append({"id": key, "geometry": mapping(clipped)})
            status = (
                "observed"
                if valid
                else "no_valid"
                if count
                else "shared_only"
                if self.centres[i]
                else "no_center"
                if overlap > 0
                else "outside_grid"
            )
            results.append(
                {"id": key, "status": status, "gridArea": overlap, "parcelArea": poly.area, **row}
            )
        return {
            "rows": results,
            "parcels": parcels,
            "outside": outside,
            "shared": int(self.shared.sum()),
            "changed": stats["changed"] - outside["changed"],
            "unobserved": sum(r["valid"] == 0 for r in results),
        }


def csv_rows(zones: Json) -> bytes:
    columns = [
        "id",
        "status",
        "parcelArea",
        "gridArea",
        "pixels",
        "valid",
        "shared",
        *FIELDS,
        "changed",
        "area",
    ]
    return csv_bytes(columns, ([row[k] for k in columns] for row in zones["rows"]))
