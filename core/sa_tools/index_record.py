"""Verify early vegetation-index records without clipping valid observations."""

from sa_spec.models import Issue, Json

from sa_tools.raster_source import RevisionSource
from sa_tools.stored_json import stored_number, stored_positive


def _range(stats: Json, valid: int) -> None:
    low = stored_number(stats, "min")
    high = stored_number(stats, "max")
    mean = stored_number(stats, "mean")
    outside = stats.get("outside")
    if low > high or type(outside) is not int or not 0 <= outside <= valid:
        raise Issue("integrity")
    if bool(outside) != (low < -1 or high > 1):
        raise Issue("integrity")
    if (low > 1 or high < -1) and outside != valid:
        raise Issue("integrity")
    if valid == 1 and low != high:
        raise Issue("integrity")
    # A constant three-pixel grid can have mean 0.10000000000000002
    # when each pixel equals 0.1. Use the original sum-then-divide order
    # at both bounds instead of adding an arbitrary comparison tolerance.
    try:
        if not min(low, low * valid / valid) <= mean <= max(high, high * valid / valid):
            raise Issue("integrity")
    except OverflowError as exc:
        raise Issue("integrity") from exc


def check_legacy_index(result: Json, source: RevisionSource) -> None:
    from sa_data.ndvi_review import verify_saved_index
    from sa_data.pixel_table import ndvi_table, pixel_report
    from sa_data.result_archive import canonical

    stats = result.get("stats")
    if not isinstance(stats, dict):
        raise Issue("integrity")
    width, height = stored_positive(result, "width"), stored_positive(result, "height")
    total = width * height
    valid = stored_positive(stats, "valid")
    if stored_positive(result, "count") != valid or stored_positive(stats, "windows") > total:
        raise Issue("integrity")
    pixel_area = stored_number(result, "pixelArea")
    try:
        table = ndvi_table(stats, total, pixel_area)
        # The numerical table came first. Some versions have this table
        # without the labelled report, and the earliest have neither.
        if "validity" in result and canonical(result["validity"]) != canonical(table):
            raise Issue("integrity")
        if "pixelReport" in result and canonical(result["pixelReport"]) != canonical(
            pixel_report(stats, table)
        ):
            raise Issue("integrity")
    except (ValueError, TypeError, OverflowError) as exc:
        raise Issue("integrity") from exc
    _range(stats, valid)
    with source.raster(result) as stream:
        grid = verify_saved_index(stream, width, height, stats)
    extent = result.get("extent")
    if (
        grid is None
        or stored_positive(result, "crs") != grid.code
        or not isinstance(extent, list)
        or any(type(v) not in (int, float) for v in extent)
        or extent != grid.extent
        or pixel_area != grid.area
    ):
        raise Issue("integrity")
