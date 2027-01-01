"""Verify early vegetation-index records without clipping valid observations."""

from sa_spec.models import Issue, Json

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


def check_legacy_index(result: Json) -> None:
    from sa_data.pixel_table import ndvi_table

    stats = result.get("stats")
    if not isinstance(stats, dict):
        raise Issue("integrity")
    total = stored_positive(result, "width") * stored_positive(result, "height")
    valid = stored_positive(stats, "valid")
    if stored_positive(result, "count") != valid or stored_positive(stats, "windows") > total:
        raise Issue("integrity")
    pixel_area = stored_number(result, "pixelArea")
    try:
        ndvi_table(stats, total, pixel_area)
    except (ValueError, TypeError, OverflowError) as exc:
        raise Issue("integrity") from exc
    _range(stats, valid)
