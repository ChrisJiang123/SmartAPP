"""Assign pixel centres to disjoint parcels, with deterministic ownership on boundaries."""

import math
from typing import Any

import numpy as np
import shapely as sh  # type: ignore[import-untyped]
from numpy.typing import NDArray
from pyproj.exceptions import ProjError
from sa_crs.plane import require_zonal_projection
from sa_spec import zh
from sa_spec.models import DetailedIssue, File, Issue, Json
from shapely.geometry import mapping  # type: ignore[import-untyped]

from sa_data.formats import csv_bytes
from sa_data.ndvi import Grid
from sa_data.parcel_geometry import overlap
from sa_data.parcels import parse, project

FIELDS = ("stable", "increase", "decrease", "beforeInvalid", "afterInvalid", "bothInvalid")


def pixel_percent(count: int, total: int) -> float | None:
    """Use the same precision when reading a table that predates percentage columns."""
    return round(100 * count / total, 6) if total else None


def _summary(values: list[int], pixel_area: float, shared: int) -> Json:
    row: Json = dict(zip(FIELDS, values, strict=True))
    pixels = sum(values)
    valid = sum(values[:3])
    changed = values[1] + values[2]
    row.update(
        pixels=pixels,
        valid=valid,
        nodata=pixels - valid,
        changed=changed,
        shared=shared,
        area=changed * pixel_area if valid else None,
        validPercent=pixel_percent(valid, pixels),
        changedPercent=pixel_percent(changed, valid),
    )
    return row


def _areas(total: float, covered: float, extent: str) -> Json:
    # The archival zonal._area_stats check addresses overlay roundoff, not survey accuracy.
    if (
        not math.isfinite(total)
        or total <= 0
        or not math.isfinite(covered)
        or covered < 0
        or (covered > total and not math.isclose(covered, total, rel_tol=1e-9))
    ):
        raise Issue("zonal_area")
    covered = min(total, covered)
    return {
        "extent": extent,
        "gridArea": covered,
        "parcelArea": total,
        "gridPercent": round(100 * covered / total, 6),
    }


def drawn_face(clipped: Any) -> Any:
    # A second island may touch the grid along a line. The map retains
    # only the polygonal components, including in early saved results.
    if clipped.geom_type == "GeometryCollection":
        return sh.union_all([g for g in clipped.geoms if g.area > 0])
    return clipped


class ZoneLayer:
    """Project the original parcels without allocating a raster or sampling pixels."""

    def __init__(self, file: File, source: int | None, code: int):
        layer = parse(file, parcel=True)
        self.gpkg = file.name.lower().endswith(".gpkg")
        if source is None:
            if not file.name.lower().endswith((".shp", ".gpkg")) or layer.assumed:
                raise Issue("zonal_source")
            source = layer.code
        self.source = source
        self.parcel_example = layer.parcel_example
        self.notes = layer.notes()
        self.reference_warning = (
            zh.ZONAL_NO_CRS.format(name=file.name, code=source) if layer.assumed else None
        )
        if not layer.assumed and layer.code != source:
            raise DetailedIssue(
                "source_conflict",
                zh.LAYER_SOURCE_CONFLICT.format(name=file.name, actual=layer.code, source=source),
            )
        require_zonal_projection(source)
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
            project([layer], code)
        except ProjError as exc:
            raise Issue("crs") from exc
        if conflict := overlap(layer.items, layer.name):
            raise DetailedIssue("overlap", conflict)
        order = sorted(range(len(layer.keys)), key=layer.keys.__getitem__)
        self.keys = [layer.keys[i] for i in order]
        self.shapes = [layer.items[i] for i in order]


class Zonal(ZoneLayer):
    def __init__(self, file: File, source: int | None, grid: Grid, width: int, height: int):
        super().__init__(file, source, grid.code)
        self.index = sh.STRtree(self.shapes)
        self.frame = sh.box(*grid.extent)
        self.grid = grid
        self.x = grid.extent[0] + (np.arange(width) + 0.5) * grid.dx
        self.y = grid.extent[3] - (np.arange(height) + 0.5) * grid.dy
        if not (np.all(np.diff(self.x) > 0) and np.all(np.diff(self.y) < 0)):
            raise Issue("grid")
        self.counts = np.zeros((len(self.keys) + 1, len(FIELDS)), dtype=np.int64)
        self.windows: list[tuple[int, int, int, int]] = []
        self._row_order = True
        self.covered = 0
        self.centres = np.zeros(len(self.keys) + 1, dtype=bool)
        self.shared = np.zeros(len(self.keys) + 1, dtype=np.int64)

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
        # In row order all earlier strips end above this strip, and its previous
        # tiles end to our left. After an arbitrary insertion, check the entire history.
        ordered = self._row_order
        if ordered and self.windows:
            _, last_top, last_right, last_bottom = self.windows[-1]
            ordered = y >= last_bottom or (y == last_top and y + h == last_bottom and x >= last_right)
        if not ordered and any(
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
        self._row_order = ordered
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
            row = _summary(self.counts[i].tolist(), stats["pixelArea"], int(self.shared[i]))
            count, valid = row["pixels"], row["valid"]
            if not i:
                outside = row
                continue
            poly = self.shapes[i - 1]
            full = self.frame.covers(poly)
            clipped = poly if full else self.frame.intersection(poly)
            overlap = float(clipped.area)
            extent = "full" if full else "partial" if overlap > 0 else "outside"
            row.update(_areas(float(poly.area), overlap, extent))
            if not overlap and (count or self.centres[i]):
                raise Issue("zonal_balance")
            if overlap:
                parcels.append({"id": key, "geometry": mapping(drawn_face(clipped))})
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
            results.append({"id": key, "status": status, **row})
        extents = {r["extent"] for r in results}
        inside = _summary(
            self.counts[1:].sum(axis=0).tolist(), stats["pixelArea"], int(self.shared.sum())
        )
        inside.update(
            _areas(
                math.fsum(r["parcelArea"] for r in results),
                math.fsum(r["gridArea"] for r in results),
                next(iter(extents)) if len(extents) == 1 else "partial",
            )
        )
        return {
            "partial": sum(r["extent"] == "partial" for r in results),
            "inside": inside,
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


def balance_rows(zones: Json) -> bytes:
    # Preserve the archive's complete ledger without mixing a subtotal into the rows.
    names = {
        "pixels": "pixels",
        "valid": "valid",
        "nodata": "nodata",
        "stable": "stable",
        "increase": "increase",
        "decrease": "decrease",
        "before_only_invalid": "beforeInvalid",
        "after_only_invalid": "afterInvalid",
        "both_invalid": "bothInvalid",
        "changed": "changed",
        "changed_area_m2": "area",
        "changed_percent": "changedPercent",
        "shared_center_pixels": "shared",
        "coverage_status": "status",
        "grid_extent": "extent",
        "parcel_area_m2": "parcelArea",
        "in_grid_area_m2": "gridArea",
        "grid_coverage_percent": "gridPercent",
        "valid_pixel_percent": "validPercent",
    }
    return csv_bytes(
        ["zone_type", "parcel_id", *names],
        (
            [
                "parcel" if "id" in row else "outside",
                row.get("id"),
                *(row.get(k) for k in names.values()),
            ]
            for row in [*zones["rows"], zones["outside"]]
        ),
    )
