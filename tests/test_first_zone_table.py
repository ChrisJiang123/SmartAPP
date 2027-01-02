"""Reconcile both generations of the project's original zonal.csv."""

import csv
from contextlib import closing
from io import BytesIO, StringIO
from zipfile import ZipFile

import pytest
from sa_spec.models import Issue
from test_legacy_zone_rows import check_broken, unstamped, zone_map
from test_legacy_zone_totals import original_layout
from test_saved_zone_tables import stored_pair, swap_measurements


@pytest.mark.parametrize("drawings", [True, False])
def test_K01_05_K07_06_K18_03_reject_early_row_swap_even_without_drawing(tmp_path, drawings):
    def edit(zones):
        swap_measurements(zones)
        original_layout(zones, drawings=drawings)

    check_broken(tmp_path / "总数未变.smartapp", edit)


@pytest.mark.parametrize("modern", [False, True])
def test_K01_05_K07_06_K18_03_single_table_label_and_unobserved_zero(tmp_path, modern):
    from sa_data.change_review import verify_saved_tables

    zones, _ = stored_pair(tmp_path / "单表.smartapp")
    original_layout(zones, drawings=False)
    # These are the two spellings written before and after CSV quoting
    # included existing apostrophes. Escaping = is required in both.
    zones["rows"][0]["id"] = "'A"
    zones["rows"][1]["id"] = "=B"
    header = [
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
    text = StringIO(newline="")
    writer = csv.DictWriter(text, fieldnames=header)
    writer.writeheader()
    for row in zones["rows"]:
        tag = row["id"]
        if tag == "=B" or (tag == "'A" and modern):
            tag = "'" + tag
        writer.writerow(row | {"id": tag})
    body = BytesIO()
    with ZipFile(body, "w") as z:
        z.writestr("zonal.csv", text.getvalue().encode("utf-8-sig"))
    with ZipFile(body) as archive:
        verify_saved_tables(archive, zones)
        zones["rows"][0]["id"] = "A"
        with pytest.raises(Issue, match="integrity"):
            verify_saved_tables(archive, zones)


def test_K01_05_K07_06_K18_03_preserve_earlier_project_and_bytes(tmp_path):
    app, key, original = zone_map(tmp_path / "存档.smartapp")
    saved = app.db.raster(key, 1, archive=True)
    unstamped(app, key, lambda z: original_layout(z, drawings=True))
    assert app.db.raster(key, 1, archive=True) == saved
    with closing(app.db.connect()) as db:
        assert db.execute("SELECT sha256 FROM rasters").fetchone()[0] == original["rasterId"]
