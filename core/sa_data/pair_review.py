"""Check change rasters against the ordered inputs without keeping a third grid."""

import hashlib
import math
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from decimal import ROUND_CEILING, Context, Decimal

import numpy as np
from numpy.typing import NDArray
from sa_spec import zh
from sa_spec.models import DetailedIssue, Issue, Json

from sa_data.bands import require_raster_memory
from sa_data.result_archive import canonical
from sa_data.zone_review import ZoneReview

type Samples = NDArray[np.float64]
type Labels = NDArray[np.uint8]


def windows(shape: tuple[int, ...], step: Callable[[int], None]) -> Iterator[tuple[slice, slice]]:
    for y in range(0, shape[0], 256):
        for x in range(0, shape[1], 256):
            step(2)
            yield slice(y, y + 256), slice(x, x + 256)


@dataclass(frozen=True)
class Evidence:
    shape: tuple[int, ...]
    digest: bytes
    counts: Json

    def metrics(
        self, stats: Json, table: Json, area: float, scale: float
    ) -> tuple[Json, list[list[object]]]:
        """Compare the four published rows against counts from the untouched inputs."""
        height, width = self.shape
        total = height * width
        valid, changed = self.counts["valid"], self.counts["changed"]
        expected_stats = {**self.counts, "scale": scale, "pixelArea": area, "area": changed * area}
        expected_table = {
            "total": total,
            "nodata": total - valid,
            "rows": [
                {
                    "class": key,
                    "pixels": self.counts[key],
                    "area_m2": round(self.counts[key] * area, 6),
                    "grid_percent": round(100 * self.counts[key] / total, 6),
                }
                for key in ("valid", "beforeInvalid", "afterInvalid", "bothInvalid")
            ],
        }
        try:
            matches = canonical([stats, table]) == canonical([expected_stats, expected_table])
        except (TypeError, ValueError, OverflowError) as exc:
            raise Issue("raster_review") from exc
        if not matches or not valid:
            raise Issue("raster_review")
        rates = {
            "changedPercent": round(changed / valid * 100, 2),
            "validPercent": round(valid / total * 100, 2),
        }
        return rates, [
            [zh.CHANGE_AREA_LABEL, changed * area, "m²"],
            [zh.CHANGE_RATE_LABEL, rates["changedPercent"], "%"],
            [zh.CHANGE_COVER_LABEL, rates["validPercent"], "%"],
        ]

    def verify(self, delta: Samples, classes: Labels, stats: Json, step: Callable[[int], None]) -> None:
        if (
            delta.shape != self.shape
            or classes.shape != self.shape
            or delta.dtype != np.float64
            or classes.dtype != np.uint8
            or self.counts.keys() != stats.keys()
            or any(type(stats[k]) is not int or stats[k] != v for k, v in self.counts.items())
        ):
            raise Issue("raster_review")
        actual = hashlib.sha256()
        for tile in windows(self.shape, step):
            cells, codes = delta[tile], classes[tile]
            if not np.isnan(cells[codes == 255]).all():
                raise Issue("raster_review")
            actual.update(codes.tobytes())
            actual.update(cells[codes != 255].tobytes())
        if actual.digest() != self.digest:
            raise Issue("raster_review")


def integer_cutoff(scale: Decimal, limit: float) -> float:
    """Smallest representable raw integer change meeting the recorded threshold."""
    # An unsigned 64-bit value minus a signed 64-bit value has magnitude
    # below 2**65. Keep every possible integral digit when rounding the
    # quotient upward, even if the declared scale has many decimal places.
    bound = 1 << 65
    context = Context(prec=len(str(bound)), rounding=ROUND_CEILING)
    ratio = context.divide(Decimal(str(limit)), scale.copy_abs())
    if ratio > bound:
        return math.inf
    minimum = int(ratio.to_integral_value(rounding=ROUND_CEILING))
    rounded = float(minimum)
    # Above 2**53, a NumPy comparison with a Python int could silently
    # round the boundary down. All raw differences here are exact integers.
    return math.nextafter(rounded, math.inf) if rounded < minimum else rounded


@dataclass(frozen=True)
class IntegerCheck:
    band: int
    wide: bool
    cutoff: float


def lost_differences(before: Samples, after: Samples, raw: Samples) -> NDArray[np.bool_]:
    """Check valid integer pairs after lossless conversion and before calibration."""
    # Recover the smaller operand from the difference and the larger one.
    # FastTwoSum for after + (-before) makes the residual exact in this order.
    # The reverse order can mask the lost unit in (2**56 - 1) by rounding twice.
    lost: NDArray[np.bool_] = np.where(
        np.abs(after) >= np.abs(before), after - raw != before, before + raw != after
    )
    return lost


@dataclass(frozen=True)
class HistoricalThreshold:
    scale: float
    limit: float
    cutoff: float


class HistoricalDifference:
    """Keep a single selected layer in memory to align dissimilar TIFF segment layouts."""

    def __init__(self, height: int, width: int, check: HistoricalThreshold | None = None):
        require_raster_memory(height * width * np.dtype(np.float64).itemsize)
        self.before: Samples = np.full((height, width), np.nan)
        self.position: tuple[int, int] | None = None
        self.check = check
        self.boundary: tuple[int, int] | None = None

    def add(self, first: bool, y: int, x: int, cells: Samples, step: Callable[[int], None]) -> None:
        h, w = cells.shape
        stored = self.before[y : y + h, x : x + w]
        if stored.shape != cells.shape:
            raise Issue("raster")
        if first:
            stored[:] = cells
            return
        if self.position is not None:
            return
        for tile in windows(cells.shape, lambda _: step(1)):
            left, right = stored[tile], cells[tile]
            valid = np.isfinite(left) & np.isfinite(right)
            a, b = left[valid], right[valid]
            raw = b - a
            position = loss_position(valid, lost_differences(a, b, raw))
            if position is not None:
                row, column = position
                self.position = y + tile[0].start + row + 1, x + tile[1].start + column + 1
                return
            # Continue to check for subtraction loss even after finding a
            # threshold discrepancy. Report the earliest failing operation.
            if self.check is not None and self.boundary is None:
                with np.errstate(over="ignore"):
                    delta = raw * self.check.scale
                if not np.isfinite(delta).all():
                    raise Issue("raster")
                changed = np.abs(delta) >= self.check.limit
                exact = np.abs(raw) >= self.check.cutoff
                mismatch = loss_position(valid, changed != exact)
                if mismatch is not None:
                    row, column = mismatch
                    self.boundary = y + tile[0].start + row + 1, x + tile[1].start + column + 1


def loss_position(valid: NDArray[np.bool_], lost: NDArray[np.bool_]) -> tuple[int, int] | None:
    if not lost.any():
        return None
    # Restore skipped NoData positions before adding the tile's offset.
    flat = int(np.flatnonzero(valid)[int(lost.argmax())])
    return divmod(flat, int(valid.shape[1]))


def reference(
    before: Samples,
    after: Samples,
    scale: float,
    limit: float,
    step: Callable[[int], None],
    zones: ZoneReview | None = None,
    *,
    integers: IntegerCheck | None = None,
) -> Evidence:
    # compare() will re-use the second input as scratch space. Bind class,
    # position and value first, using only the valid positions in each window.
    totals: Json = {
        k: 0
        for k in (
            "valid",
            "beforeInvalid",
            "afterInvalid",
            "bothInvalid",
            "stable",
            "increase",
            "decrease",
            "windows",
        )
    }
    expected = hashlib.sha256()
    for tile in windows(before.shape, step):
        left, right = before[tile], after[tile]
        good_left, good_right = np.isfinite(left), np.isfinite(right)
        valid = good_left & good_right
        totals["windows"] += 1
        totals["valid"] += int(valid.sum())
        totals["beforeInvalid"] += int(np.count_nonzero(good_right & ~good_left))
        totals["afterInvalid"] += int(np.count_nonzero(good_left & ~good_right))
        totals["bothInvalid"] += int(np.count_nonzero(~(good_left | good_right)))
        with np.errstate(over="ignore", invalid="ignore"):
            a, b = left[valid], right[valid]
            diff = np.subtract(b, a)
            if integers is not None and integers.wide:
                position = loss_position(valid, lost_differences(a, b, diff))
                if position is not None:
                    row, column = position
                    notice = zh.RASTER_DIFFERENCE.format(
                        band=integers.band,
                        row=tile[0].start + row + 1,
                        column=tile[1].start + column + 1,
                    )
                    raise DetailedIssue("raster", notice)
            expected_change = np.abs(diff) >= integers.cutoff if integers is not None else None
            diff *= scale
            del a, b
        if not np.isfinite(diff).all():
            raise Issue("pair_overflow")
        changed = np.abs(diff) >= limit
        if integers is not None and expected_change is not None:
            position = loss_position(valid, changed != expected_change)
            if position is not None:
                row, column = position
                notice = zh.RASTER_SCALE_CLASS.format(
                    band=integers.band, row=tile[0].start + row + 1, column=tile[1].start + column + 1
                )
                raise DetailedIssue("raster", notice)
        up = changed & (diff > 0)
        down = changed & ~up
        totals["increase"] += int(up.sum())
        totals["decrease"] += int(down.sum())
        totals["stable"] += int(np.count_nonzero(~changed))
        classes = np.full(left.shape, 255, dtype=np.uint8)
        classes[valid] = up.astype(np.uint8) + 2 * down.astype(np.uint8)
        if zones is not None:
            zones.add(tile, classes, good_left, good_right)
        expected.update(classes.tobytes())
        expected.update(diff.tobytes())
    totals["changed"] = totals["increase"] + totals["decrease"]
    totals["invalid"] = before.size - totals["valid"]
    return Evidence(before.shape, expected.digest(), totals)
