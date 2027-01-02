"""Verify early vegetation-index records without clipping valid observations."""

from xml.etree import ElementTree as ET

from sa_spec.models import Issue, Json

from sa_tools.raster_source import RevisionSource
from sa_tools.stored_json import stored_number, stored_positive


def early_index_title(previous: Json, result: Json) -> bool:
    # fdf4706 through 100b8f1 wrote an explicit False only on rename.
    # A value moving the other way or a newer record is not this layout.
    fields = {
        "analysis",
        "query",
        "stats",
        "count",
        "crs",
        "extent",
        "pixelArea",
        "calibration",
        "origin",
        "width",
        "height",
        "mode",
        "preview",
        "notices",
        "losses",
        "demo",
        "rasterId",
    }
    if previous.get("analysis") != "ndvi" or previous.keys() != fields or result.keys() != fields:
        return False
    keys = {"title", "red_band", "nir_band"}
    return (
        previous["query"].keys() == keys
        and result["query"].keys() == keys | {"named_pair"}
        and result["query"]["named_pair"] is False
    )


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


def _bands(result: Json, metadata: str) -> None:
    # Compare the exact tags emitted by each writer without parsing XML
    # from the saved image or treating decimal strings as band numbers.
    calibration, query = result.get("calibration"), result.get("query")
    if not isinstance(calibration, dict) or not isinstance(query, dict):
        raise Issue("integrity")
    tags = ET.Element("GDALMetadata")
    ET.SubElement(tags, "Item", name="DESCRIPTION", sample="0", role="description").text = "NDVI"
    for role in ("red", "nir"):
        record = calibration.get(role)
        if not isinstance(record, dict):
            raise Issue("integrity")
        band = stored_positive(record, "band")
        if band != stored_positive(query, role + "_band"):
            raise Issue("integrity")
        ET.SubElement(tags, "Item", name=role + "_band").text = str(band)
        for field in ("scale", "offset"):
            value = stored_number(record, field)
            ET.SubElement(tags, "Item", name=f"{role}_{field}").text = str(value)
    if "named_pair" in query and type(query["named_pair"]) is not bool:
        raise Issue("integrity")
    if query["red_band"] == query["nir_band"]:
        raise Issue("integrity")
    layouts = [tags]
    if "labelledBands" in result:
        labelled = result["labelledBands"]
        if (
            not isinstance(labelled, dict)
            or set(labelled) != {"red_band", "nir_band"}
            or query.get("reviewed_bands") is not True
            or stored_positive(labelled, "red_band") != query["nir_band"]
            or stored_positive(labelled, "nir_band") != query["red_band"]
        ):
            raise Issue("integrity")
        # JSON key order has no meaning. The writer used the label order
        # from the source, so compare both permutations of these two tags.
        layouts = []
        for order in (("red_band", "nir_band"), ("nir_band", "red_band")):
            layout = ET.Element("GDALMetadata")
            layout.extend(tags)
            for name in order:
                ET.SubElement(layout, "Item", name="labelled_" + name).text = str(labelled[name])
            ET.SubElement(layout, "Item", name="band_selection").text = "user_reviewed"
            layouts.append(layout)
    elif metadata == ET.tostring(tags, encoding="unicode"):
        # The first writer recorded both roles before adding the formula.
        return
    for layout in layouts:
        ET.SubElement(layout, "Item", name="formula").text = "(nir - red) / (nir + red)"
        ET.SubElement(layout, "Item", name="method").text = "ndvi/1"
        if metadata == ET.tostring(layout, encoding="unicode"):
            return
    raise Issue("integrity")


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
    _bands(result, grid.metadata)
