"""A swap of equally sized zones can preserve every aggregate in the project."""

from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from sa_spec.models import Issue
from test_legacy_zone_rows import zone_map


def swap_measurements(zones):
    a, b = zones["rows"][5:7]
    assert a["parcelArea"] == b["parcelArea"] == 200
    assert (a["area"], b["area"]) == (100, None)
    zones["rows"][5:7] = [b | {"id": "5"}, a | {"id": "6"}]


def stored_pair(path):
    app, key, result = zone_map(path)
    return result["zonal"], app.db.raster(key, 1, archive=True)


def test_K01_05_K07_06_K18_03_compare_saved_counts_by_parcel_not_total(tmp_path):
    from sa_data.change_review import verify_saved_tables

    zones, content = stored_pair(tmp_path / "有效分区.smartapp")
    with ZipFile(BytesIO(content)) as archive:
        verify_saved_tables(archive, zones)
        swap_measurements(zones)
        with pytest.raises(Issue, match="integrity"):
            verify_saved_tables(archive, zones)


@pytest.mark.parametrize("name", ["zonal.csv", "zonal_balance.csv"])
@pytest.mark.parametrize("change", ["duplicate", "omit", "compressed", "wrong", "extra"])
def test_K01_05_K07_06_K18_03_require_both_unambiguous_saved_tables(tmp_path, name, change):
    from sa_data.change_review import verify_saved_tables

    zones, content = stored_pair(tmp_path / "两张表.smartapp")
    altered = BytesIO()
    with ZipFile(BytesIO(content)) as stored, ZipFile(altered, "w") as out:
        for entry in stored.namelist():
            original = stored.read(entry)
            if entry != name:
                out.writestr(entry, original)
            elif change == "duplicate":
                out.writestr(entry, original)
                with pytest.warns(UserWarning, match="Duplicate"):
                    out.writestr(entry, original)
            elif change == "compressed":
                out.writestr(entry, original, compress_type=ZIP_DEFLATED)
            elif change == "wrong":
                different = original.replace(b"100.0", b"101.0", 1)
                assert different != original
                out.writestr(entry, different)
            elif change == "extra":
                out.writestr(entry, original + b"\r\n")
    with ZipFile(altered) as archive, pytest.raises(Issue, match="integrity"):
        verify_saved_tables(archive, zones)
