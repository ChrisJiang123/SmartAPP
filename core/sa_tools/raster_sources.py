"""Review the interpretation of an older raster without changing its recorded inputs."""

from collections.abc import Callable
from typing import Literal

from sa_data.bands import IntegerPrecisionLoss, check_block, open_scene, samples
from sa_data.ndvi import grid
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
    for role, file in zip(roles, images, strict=True):
        try:
            with open_scene([file]) as (_, page, mask):
                grid(page)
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
                if page.dtype.kind in "iu" and page.dtype.itemsize == 8:
                    check_block(page)
                    for _ in samples(page, mask, bands=selected):
                        step(1)
        except IntegerPrecisionLoss as exc:
            issues.append({"source": role, "reason": "integer", "band": exc.band})
        except Issue as exc:
            if str(exc) == "grid":
                reason = "grid"
            elif isinstance(exc, DetailedIssue) and str(exc) == "raster":
                reason = "nodata"
            else:
                reason = "read"
            issues.append({"source": role, "reason": reason})
    return issues
