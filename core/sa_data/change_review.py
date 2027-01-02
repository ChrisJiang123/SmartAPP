"""Read the final ZIP through an independent parser before storing a result."""

import csv
import hashlib
from collections.abc import Iterable
from io import BytesIO, TextIOWrapper
from itertools import zip_longest
from zipfile import ZIP_STORED, BadZipFile, ZipFile

import numpy as np
from sa_spec import zh
from sa_spec.models import Issue, Json

from sa_data.formats import needs_escape


def cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, str) and needs_escape(value):
        return "'" + value
    return str(value)


def compare(z: ZipFile, name: str, header: str, records: Iterable[Iterable[object]]) -> None:
    with z.open(name) as f, TextIOWrapper(f, encoding="utf-8-sig", newline="") as reader:
        rows = csv.reader(reader, strict=True)
        if next(rows, None) != header.split(","):
            raise Issue("integrity")
        for observed, expected in zip_longest(rows, records):
            if expected is None or observed != [cell(v) for v in expected]:
                raise Issue("integrity")


_FIELDS = [
    "id",
    "status",
    "parcelArea",
    "gridArea",
    "pixels",
    "valid",
    "shared",
    "stable",
    "increase",
    "decrease",
    "beforeInvalid",
    "afterInvalid",
    "bothInvalid",
    "changed",
    "area",
]


def _early_table(z: ZipFile, zones: Json, paired: bool) -> None:
    # The first ledger used 0.0 as a placeholder. A later CSV left that
    # cell empty when no pixel was valid, including for an old table view.
    original = current = True
    with z.open("zonal.csv") as f, TextIOWrapper(f, encoding="utf-8-sig", newline="") as reader:
        rows = csv.reader(reader, strict=True)
        if next(rows, None) != _FIELDS:
            raise Issue("integrity")
        for seen, row in zip_longest(rows, zones["rows"]):
            if row is None or not seen:
                raise Issue("integrity")
            expected = [cell(row[k]) for k in _FIELDS]
            if paired and not row["valid"]:
                expected[-1] = ""
            if seen[1:] != expected[1:]:
                raise Issue("integrity")
            # Before csv-id/1 the writer protected formula prefixes but
            # retained a literal leading apostrophe. Use one convention per file.
            key = row["id"]
            prior = "'" + key if key.lstrip().startswith(("=", "+", "-", "@")) else key
            original = original and not paired and seen[0] == prior
            current = current and seen[0] == expected[0]
            if not (original or current):
                raise Issue("integrity")


def check_zones(z: ZipFile, zones: Json) -> None:
    compare(z, "zonal.csv", ",".join(_FIELDS), ([row[key] for key in _FIELDS] for row in zones["rows"]))
    detail = [
        "pixels",
        "valid",
        "nodata",
        "stable",
        "increase",
        "decrease",
        "beforeInvalid",
        "afterInvalid",
        "bothInvalid",
        "changed",
        "area",
        "changedPercent",
        "shared",
        "status",
        "extent",
        "parcelArea",
        "gridArea",
        "gridPercent",
        "validPercent",
    ]
    header = (
        "zone_type,parcel_id,pixels,valid,nodata,stable,increase,decrease,before_only_invalid,after_only_invalid,"
        "both_invalid,changed,changed_area_m2,changed_percent,shared_center_pixels,coverage_status,grid_extent,"
        "parcel_area_m2,in_grid_area_m2,grid_coverage_percent,valid_pixel_percent"
    )
    compare(
        z,
        "zonal_balance.csv",
        header,
        (
            [kind, r.get("id"), *(r.get(key) for key in detail)]
            for kind, items in [("parcel", zones["rows"]), ("outside", [zones["outside"]])]
            for r in items
        ),
    )


def _require_tables(z: ZipFile, required: list[str]) -> None:
    names = z.namelist()
    for name in required:
        if names.count(name) != 1:
            raise Issue("integrity")
        info = z.getinfo(name)
        # All SmartApp writers store these records verbatim. Reject ambiguity
        # or unrequested compression before parsing either member.
        if (
            info.compress_type != ZIP_STORED
            or info.compress_size != info.file_size
            or info.flag_bits & 1
        ):
            raise Issue("integrity")


def _check_table(z: ZipFile, name: str, expected: set[bytes]) -> None:
    # Both grid tables have four data records. Check the known byte lengths
    # first so reading a damaged project never allocates an arbitrary member.
    _require_tables(z, [name])
    if z.getinfo(name).file_size not in {len(data) for data in expected}:
        raise Issue("integrity")
    try:
        if z.read(name) not in expected:
            raise Issue("integrity")
    except (BadZipFile, EOFError, OSError, RuntimeError) as exc:
        raise Issue("integrity") from exc


def verify_saved_classes(z: ZipFile, stats: Json) -> None:
    # The early writer used Python rounding throughout. Its successor
    # rounds the three measured classes with NumPy. Require one complete
    # writer's output. A common area tolerance could hide a swapped count.
    header = "class,pixels,area_m2\r\n"
    original = current = header
    for key in ("stable", "increase", "decrease", "invalid"):
        count = stats[key]
        area = count * stats["pixelArea"]
        old = round(area, 6)
        new = old if key == "invalid" else float(np.round(area, decimals=6))
        original += f"{key},{count},{old}\r\n"
        current += f"{key},{count},{new}\r\n"
    _check_table(z, "pixels.csv", {original.encode(), current.encode()})


def verify_saved_validity(z: ZipFile, table: Json, *, early: bool) -> None:
    # A row without percentages still fixes the original observation period.
    # Never combine a three-column header with a later four-column row.
    def encode(columns: tuple[str, ...]) -> bytes:
        lines = [",".join(columns)]
        lines.extend(",".join(str(row[key]) for key in columns) for row in table["rows"])
        return ("\r\n".join(lines) + "\r\n").encode()

    common = ("class", "pixels", "area_m2")
    layouts = {encode((*common, "grid_percent"))}
    if early:
        layouts.add(encode(common))
    _check_table(z, "validity.csv", layouts)


def verify_saved_tables(z: ZipFile, zones: Json) -> None:
    """Compare the full ledger with the files produced by the same revision."""
    names = z.namelist()
    early = "inside" not in zones
    paired = "zonal_balance.csv" in names
    required = ["zonal.csv"]
    if not early or paired:
        required.append("zonal_balance.csv")
    _require_tables(z, required)
    try:
        if early:
            _early_table(z, zones, paired)
        else:
            check_zones(z, zones)
    except (BadZipFile, csv.Error, UnicodeError, EOFError, OSError, RuntimeError) as exc:
        raise Issue("integrity") from exc


def verify_change(
    buffer: BytesIO,
    digests: dict[str, bytes],
    stats: Json,
    zones: Json | None,
    validity: Json,
    examples: dict[str, str],
) -> None:
    expected = ["change.tif", "difference.tif", "pixels.csv", "validity.csv"]
    if zones is not None:
        expected.extend(["zonal.csv", "zonal_balance.csv"])
    warning = zh.change_example(examples, bool(zones and zones.get("parcelExample")))
    if warning:
        expected.append("sample.txt")
    try:
        with ZipFile(buffer) as z:
            if sorted(z.namelist()) != sorted(expected):
                raise Issue("integrity")
            for name in ("change.tif", "difference.tif"):
                with z.open(name) as original:
                    digest = hashlib.sha256()
                    while chunk := original.read(1024 * 1024):
                        digest.update(chunk)
                    if digest.digest() != digests[name]:
                        raise Issue("integrity")
            compare(
                z,
                "pixels.csv",
                "class,pixels,area_m2",
                (
                    [
                        k,
                        stats[k],
                        round(stats[k] * stats["pixelArea"], 6)
                        if k == "invalid"
                        else float(np.round(stats[k] * stats["pixelArea"], decimals=6)),
                    ]
                    for k in ("stable", "increase", "decrease", "invalid")
                ),
            )
            compare(
                z,
                "validity.csv",
                "class,pixels,area_m2,grid_percent",
                ([r["class"], r["pixels"], r["area_m2"], r["grid_percent"]] for r in validity["rows"]),
            )
            if zones is not None:
                verify_saved_tables(z, zones)
            if warning and z.read("sample.txt") != warning.encode("utf-8-sig"):
                raise Issue("integrity")
    except (BadZipFile, csv.Error, UnicodeError, EOFError, OSError) as exc:
        raise Issue("integrity") from exc
