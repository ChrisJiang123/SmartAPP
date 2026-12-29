"""Recognise only complete, unaltered sample planes with the same invalid cells."""

import hashlib

import numpy as np
from numpy.typing import NDArray

# Archive B raster.sample(), decoded in native row order before comparison.
PAIR = {
    (384, 512): {
        "5f4ea09027743403e1e202593fb41b9f3a287e0c589c2ac1e25af2ddcdeac0cb": "before",
        "bcb6db74168a050fd2cc5adea934048df812edeef2e47f10ad53963b6f806a5e": "after",
    }
}


def plane_digest(plane: NDArray[np.float64]) -> str:
    pixels = np.array(plane, dtype="<f8", order="C", copy=True)
    pixels[~np.isfinite(pixels)] = np.nan
    return hashlib.sha256(memoryview(pixels)).hexdigest()


def pair_examples(before: NDArray[np.float64], after: NDArray[np.float64]) -> dict[str, str]:
    result: dict[str, str] = {}
    for role, values in (("before", before), ("after", after)):
        known = PAIR.get((values.shape[0], values.shape[1]))
        if known and (original := known.get(plane_digest(values))):
            result[role] = original
    return result
