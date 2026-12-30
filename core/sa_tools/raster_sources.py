"""Review the interpretation of an older raster without changing its recorded inputs."""

from typing import Literal

from sa_data.bands import open_scene
from sa_data.ndvi import grid
from sa_spec.models import DetailedIssue, File, Issue, Json


def review_headers(analysis: Literal["ndvi", "change"], files: list[File]) -> list[Json]:
    """Preserve source order across vector sidecars. Do not expose filenames or tag values."""
    images = [f for f in files if f.name.lower().endswith((".tif", ".tiff"))]
    roles = ("image",) if analysis == "ndvi" else ("before", "after")
    if len(images) != len(roles) or (analysis == "ndvi" and len(files) != 1):
        return [{"source": "batch", "reason": "inputs"}]
    issues: list[Json] = []
    for role, file in zip(roles, images, strict=True):
        try:
            with open_scene([file]) as (_, page, _):
                grid(page)
        except Issue as exc:
            if str(exc) == "grid":
                reason = "grid"
            elif isinstance(exc, DetailedIssue) and str(exc) == "raster":
                reason = "nodata"
            else:
                reason = "read"
            issues.append({"source": role, "reason": reason})
    return issues
