"""Check change rasters against the ordered inputs without keeping a third grid."""

import hashlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray
from sa_spec import zh
from sa_spec.models import DetailedIssue, Issue, Json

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


def lost_differences(before: Samples, after: Samples, raw: Samples) -> NDArray[np.bool_]:
    """Check valid integer pairs after lossless conversion and before calibration."""
    # Recover the smaller operand from the difference and the larger one.
    # FastTwoSum for after + (-before) makes the residual exact in this order.
    # The reverse order can mask the lost unit in (2**56 - 1) by rounding twice.
    lost: NDArray[np.bool_] = np.where(
        np.abs(after) >= np.abs(before), after - raw != before, before + raw != after
    )
    return lost


def reference(
    before: Samples,
    after: Samples,
    scale: float,
    limit: float,
    step: Callable[[int], None],
    zones: ZoneReview | None = None,
    *,
    integer_band: int | None = None,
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
            if integer_band is not None:
                lost = lost_differences(a, b, diff)
                if lost.any():
                    # Restore skipped NoData positions before adding the tile's offset.
                    flat = int(np.flatnonzero(valid)[int(lost.argmax())])
                    row, column = divmod(flat, valid.shape[1])
                    notice = zh.RASTER_DIFFERENCE.format(
                        band=integer_band, row=tile[0].start + row + 1, column=tile[1].start + column + 1
                    )
                    raise DetailedIssue("raster", notice)
            diff *= scale
            del a, b
        if not np.isfinite(diff).all():
            raise Issue("pair_overflow")
        changed = np.abs(diff) >= limit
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
