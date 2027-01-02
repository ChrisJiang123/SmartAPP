"""An unchanged invalid total does not prove which acquisition lacked observations."""

from io import BytesIO
from zipfile import ZipFile

import pytest
from sa_spec.models import Issue
from test_legacy_change_counts import check_invalid_change


@pytest.mark.parametrize("before,after,both", [(2, 0, 1), (1, 2, 0), (0, 0, 3)])
def test_K01_05_K07_06_K18_03_restore_actual_missing_periods(tmp_path, before, after, both):
    edit = (
        "json_set(json_remove(result,'$.validity'),'$.stats.beforeInvalid',"
        f"{before},'$.stats.afterInvalid',{after},'$.stats.bothInvalid',{both})"
    )
    check_invalid_change(tmp_path / "分期缺测", edit)


@pytest.mark.parametrize("percent", [True, False])
@pytest.mark.parametrize("fault", ["valid", "amount", "class", "extra", "truncated", "percentage"])
def test_K01_05_K07_06_K18_03_three_and_four_column_validity(percent, fault):
    from sa_data.change_review import verify_saved_validity
    from sa_data.pixel_table import change_table

    stats = {
        "stable": 3,
        "changed": 2,
        "increase": 1,
        "decrease": 1,
        "area": 200.0,
        "valid": 5,
        "invalid": 3,
        "beforeInvalid": 1,
        "afterInvalid": 1,
        "bothInvalid": 1,
        "pixelArea": 100.0,
    }
    table = change_table(stats, 8)
    records = [
        "class,pixels,area_m2,grid_percent",
        "valid,5,500.0,62.5",
        "beforeInvalid,1,100.0,12.5",
        "afterInvalid,1,100.0,12.5",
        "bothInvalid,1,100.0,12.5",
    ]
    if not percent:
        records = [r.rsplit(",", 1)[0] for r in records]
    if fault == "amount":
        records[2] = records[2].replace("100.0", "101.0")
    elif fault == "class":
        records[3] = records[2]
    elif fault == "extra":
        records.append(records[2])
    elif fault == "truncated":
        records.pop()
    elif fault == "percentage":
        records[1] = "valid,5,500.0,62.4"
    data = BytesIO()
    with ZipFile(data, "w") as writer:
        writer.writestr("validity.csv", "\r\n".join(records) + "\r\n")
    with ZipFile(data) as stored:
        if fault == "valid":
            verify_saved_validity(stored, table, early=not percent)
            if not percent:
                with pytest.raises(Issue, match="integrity"):
                    verify_saved_validity(stored, table, early=False)
        else:
            with pytest.raises(Issue, match="integrity"):
                verify_saved_validity(stored, table, early=not percent)
