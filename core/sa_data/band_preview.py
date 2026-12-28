"""Collect a bounded nearest-centre preview during the existing statistics pass."""

import base64
import math

import numpy as np
from numpy.typing import NDArray
from sa_spec.models import Json


class BandPreview:
    def __init__(self, width: int, height: int, count: int) -> None:
        # Cap all thumbnails together at one MiB of byte samples before Base64.
        edge = min(80, max(1, math.isqrt(1024 * 1024 // count)))
        scale = min(1.0, edge / max(width, height))
        w = max(1, round(width * scale))
        h = max(1, round(height * scale))
        self.data = np.full((count, h, w), np.nan, dtype=np.float64)
        self.x = (2 * np.arange(w, dtype=np.int64) + 1) * width // (2 * w)
        self.y = (2 * np.arange(h, dtype=np.int64) + 1) * height // (2 * h)

    def add(self, index: int, y: int, x: int, cells: NDArray[np.float64]) -> None:
        rows, cols = cells.shape
        left, right = self.x.searchsorted([x, x + cols])
        top, bottom = self.y.searchsorted([y, y + rows])
        if left == right or top == bottom:
            return
        self.data[index, top:bottom, left:right] = cells[
            np.ix_(self.y[top:bottom] - y, self.x[left:right] - x)
        ]

    def render(self, index: int, stats: Json) -> Json:
        sample = self.data[index]
        height, width = sample.shape
        output = np.zeros(sample.shape, dtype=np.uint8)
        valid = np.isfinite(sample)
        if valid.any():
            low, high = stats["min"], stats["max"]
            if low == high:
                output[valid] = 128
            else:
                # Preserve zero as transparent, including when zero is a valid measured value.
                factor = 0.5 if not math.isfinite(high - low) else 1.0
                ratio = (sample[valid] * factor - low * factor) / (high * factor - low * factor)
                output[valid] = 1 + np.rint(ratio * 254).clip(0, 254).astype(np.uint8)
        return {
            "width": width,
            "height": height,
            "pixels": base64.b64encode(output.tobytes()).decode("ascii"),
        }
