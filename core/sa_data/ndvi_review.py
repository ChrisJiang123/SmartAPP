"""Compare a computed NDVI grid against the original band pair before writing it."""

import math
from collections.abc import Callable, Iterator

import numpy as np
from numpy.typing import NDArray
from sa_spec.models import Issue, Json

type Values = NDArray[np.float64]


def verify_index(
    red: Values, nir: Values, a: Json, b: Json, values: Values, stats: Json, step: Callable[[int], None]
) -> None:
    if values.shape != red.shape or values.dtype != np.float64 or not isinstance(stats, dict):
        raise Issue("raster_review")
    height, width = red.shape
    expected: Json = {
        "total": red.size,
        "windows": 0,
        "outside": 0,
        "min": math.inf,
        "max": -math.inf,
        "valid": 0,
        "redInvalid": 0,
        "nirInvalid": 0,
        "bothInvalid": 0,
        "zero": 0,
        "unstable": 0,
    }

    def review() -> Iterator[float]:
        for i in range(0, height, 256):
            for j in range(0, width, 256):
                step(2)
                expected["windows"] += 1
                tile = np.s_[i : i + 256, j : j + 256]
                left, right = red[tile], nir[tile]
                visible_r, visible_n = np.isfinite(left), np.isfinite(right)
                expected["bothInvalid"] += int(np.count_nonzero(~(visible_r | visible_n)))
                expected["redInvalid"] += int(np.count_nonzero(visible_n & ~visible_r))
                expected["nirInvalid"] += int(np.count_nonzero(visible_r & ~visible_n))
                candidate = visible_n & visible_r
                r = left[candidate] * a["scale"] + a["offset"]
                n = right[candidate] * b["scale"] + b["offset"]
                # The same denominator rule as archive B. Keep the independent
                # calculation separate from the analysis window implementation.
                denominator = n + r
                level = np.maximum(np.abs(n), np.abs(r))
                limit = np.maximum(level, max(abs(b["offset"]), abs(a["offset"]))) * (4 * math.ulp(1.0))
                exact = denominator == 0
                valid = np.abs(denominator) > limit
                expected["zero"] += int(np.count_nonzero(exact))
                expected["unstable"] += int(np.count_nonzero(~(valid | exact)))
                ratio = (n[valid] - r[valid]) / denominator[valid]
                presented = values[tile]
                mask = candidate.copy()
                mask[candidate] = valid
                if (
                    not np.isnan(presented[~mask]).all()
                    or not np.array_equal(presented[mask], ratio)
                    or not np.isfinite(ratio).all()
                ):
                    raise Issue("raster_review")
                if ratio.size:
                    expected["valid"] += ratio.size
                    expected["outside"] += int(np.count_nonzero((ratio < -1) | (ratio > 1)))
                    expected["min"] = min(expected["min"], float(ratio.min()))
                    expected["max"] = max(expected["max"], float(ratio.max()))
                    yield from ratio.tolist()

    try:
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            total = math.fsum(review())
            expected["mean"] = total / expected["valid"]
    except ArithmeticError as exc:
        raise Issue("raster_review") from exc
    if stats.keys() != expected.keys() or any(
        type(stats[k]) is not type(v) or stats[k] != v for k, v in expected.items()
    ):
        raise Issue("raster_review")
