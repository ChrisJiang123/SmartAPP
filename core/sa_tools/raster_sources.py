"""Review the interpretation of an older raster without changing its recorded inputs."""

from collections.abc import Callable
from typing import Literal

from sa_data.bands import IntegerPrecisionLoss, check_block, open_scene, samples
from sa_data.ndvi import Grid, grid
from sa_data.pair_review import HistoricalDifference
from sa_spec.models import DetailedIssue, File, Issue, Json


def review_headers(
    analysis: Literal["ndvi", "change"],
    files: list[File],
    *,
    selected: tuple[int, ...] | None = None,
    step: Callable[[int], None] = lambda _: None,
) -> list[Json]:
    """Read headers alone by default. Only explicit band selections request precision checks."""
    images = [f for f in files if f.name.lower().endswith((".tif", ".tiff"))]
    roles = ("image",) if analysis == "ndvi" else ("before", "after")
    if len(images) != len(roles) or (analysis == "ndvi" and len(files) != 1):
        return [{"source": "batch", "reason": "inputs"}]
    issues: list[Json] = []
    layers: list[tuple[str, File, bool]] = []
    grids: list[tuple[Grid, int, int]] = []
    for role, file in zip(roles, images, strict=True):
        try:
            with open_scene([file]) as (_, page, mask):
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
                if page.dtype.kind in "iu":
                    grids.append((layout, page.imagelength, page.imagewidth))
                    layers.append((role, file, page.dtype.itemsize == 8))
        except Issue as exc:
            if str(exc) == "grid":
                reason = "grid"
            elif isinstance(exc, DetailedIssue) and str(exc) == "raster":
                reason = "nodata"
            else:
                reason = "read"
            issues.append({"source": role, "reason": reason})
    if not selected or not any(wide for _, _, wide in layers):
        return issues

    pair: HistoricalDifference | None = None
    if len(grids) == 2:
        if grids[0] != grids[1]:
            issues.append({"source": "pair", "reason": "grid"})
        else:
            try:
                _, height, width = grids[0]
                pair = HistoricalDifference(height, width)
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
    if not issues and pair is not None and pair.position is not None:
        row, column = pair.position
        issues.append(
            {"source": "pair", "reason": "difference", "band": selected[0], "row": row, "column": column}
        )
    return issues
