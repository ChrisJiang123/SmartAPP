"""Review the interpretation of an older raster without changing its recorded inputs."""

from collections.abc import Callable
from typing import Literal

from sa_data.bands import IntegerPrecisionLoss, check_block, metadata, open_scene, samples
from sa_data.ndvi import Calibration, Grid, calibration, grid
from sa_data.pair_review import HistoricalDifference, HistoricalThreshold, integer_cutoff
from sa_spec.models import PAIR_MAX, PAIR_MIN, DetailedIssue, File, Issue, Json


def review_headers(
    analysis: Literal["ndvi", "change"],
    files: list[File],
    *,
    selected: tuple[int, ...] | None = None,
    threshold: float | None = None,
    step: Callable[[int], None] = lambda _: None,
) -> list[Json]:
    """Read headers alone by default. Only explicit band selections request precision checks."""
    images = [f for f in files if f.name.lower().endswith((".tif", ".tiff"))]
    roles = ("image",) if analysis == "ndvi" else ("before", "after")
    if len(images) != len(roles) or (analysis == "ndvi" and len(files) != 1):
        return [{"source": "batch", "reason": "inputs"}]
    issues: list[Json] = []
    coefficients: list[Calibration] = []
    layers: list[tuple[str, File, bool]] = []
    grids: list[tuple[Grid, int, int]] = []
    for role, file in zip(roles, images, strict=True):
        try:
            with open_scene([file]) as (_, page, _mask):
                layout = grid(page)
                if selected is None:
                    continue
                if (
                    len(selected) != (2 if analysis == "ndvi" else 1)
                    or any(type(i) is not int or not 1 <= i <= page.samplesperpixel for i in selected)
                    or len(set(selected)) != len(selected)
                ):
                    issues.append({"source": role, "reason": "inputs"})
                    continue
                if (
                    page.dtype is None
                    or page.axes not in ("YX", "YXS", "SYX")
                    or page.dtype.kind not in "iuf"
                ):
                    raise Issue("raster")
                # Inspect only the chosen bands. Validate the XML container
                # before reading calibration, just as in a fresh computation.
                metadata(page, False)
                for band in selected:
                    try:
                        value = calibration(page, band)
                    except Issue as exc:
                        if str(exc) != "calibration":
                            raise
                        issues.append({"source": role, "reason": "calibration", "band": band})
                    else:
                        if analysis == "change":
                            coefficients.append(value)
                grids.append((layout, page.imagelength, page.imagewidth))
                if page.dtype.kind in "iu":
                    layers.append((role, file, page.dtype.itemsize == 8))
        except Issue as exc:
            if str(exc) == "grid":
                reason = "grid"
            elif isinstance(exc, DetailedIssue) and str(exc) == "raster":
                reason = "nodata"
            else:
                reason = "read"
            issues.append({"source": role, "reason": reason})
    if not selected:
        return issues
    if len(grids) == 2 and grids[0] != grids[1]:
        issues.append({"source": "pair", "reason": "grid"})
    comparison = None
    if not issues and len(layers) == 2 and len(coefficients) == 2 and threshold is not None:
        before, after = coefficients
        scale = before.declared["scale"]
        if type(threshold) not in (int, float) or not PAIR_MIN <= threshold <= PAIR_MAX:
            issues.append({"source": "pair", "reason": "inputs"})
        elif (
            before.declared == after.declared
            and before.record["unit"] == after.record["unit"]
            and scale.copy_abs() != 1
        ):
            # A unit gain cannot move an exact integer across the recorded
            # threshold. Keep ordinary small-integer reviews header-only.
            comparison = HistoricalThreshold(float(scale), threshold, integer_cutoff(scale, threshold))
    if comparison is not None or any(wide for _, _, wide in layers):
        _review_integers(layers, grids, selected, step, issues, comparison)

    # Resolve grid and sample errors first. Their correction can change
    # which sources and which calibration values are comparable.
    if not issues and len(coefficients) == 2:
        before, after = coefficients
        for key in ("scale", "offset"):
            if before.declared[key] != after.declared[key]:
                issues.append({"source": "pair", "reason": key, "band": selected[0]})
    return issues


def _review_integers(
    layers: list[tuple[str, File, bool]],
    grids: list[tuple[Grid, int, int]],
    selected: tuple[int, ...],
    step: Callable[[int], None],
    issues: list[Json],
    comparison: HistoricalThreshold | None,
) -> None:
    pair: HistoricalDifference | None = None
    if len(layers) == 2 and grids[0] == grids[1]:
        try:
            _, height, width = grids[0]
            pair = HistoricalDifference(height, width, comparison)
        except (Issue, MemoryError):
            issues.append({"source": "pair", "reason": "memory"})

    for role, file, wide in layers:
        if not wide and pair is None:
            continue
        try:
            with open_scene([file]) as (_, page, mask):
                check_block(page)
                for _, y, x, cells in samples(page, mask, bands=selected):
                    step(1)
                    if pair is not None:
                        try:
                            pair.add(role == "before", y, x, cells, step)
                        except MemoryError:
                            # Release the saved band, but keep checking each source
                            # independently for loss on conversion.
                            pair = None
                            issues.append({"source": "pair", "reason": "memory"})
        except IntegerPrecisionLoss as exc:
            issues.append({"source": role, "reason": "integer", "band": exc.band})
        except MemoryError:
            pair = None
            issues.append({"source": role, "reason": "memory_read"})
        except Issue:
            issues.append({"source": role, "reason": "read"})
    if not issues and pair is not None:
        position = pair.position or pair.boundary
        if position is not None:
            row, column = position
            reason = "difference" if pair.position is not None else "threshold"
            issues.append(
                {"source": "pair", "reason": reason, "band": selected[0], "row": row, "column": column}
            )
