"""Stable totals must not disguise changes to direction in an early change map."""

from io import BytesIO
from zipfile import ZipFile

import pytest
from sa_spec.models import Issue
from test_legacy_change_counts import check_invalid_change


@pytest.mark.parametrize("up,down", [(3, 0), (0, 3), (1, 2)])
def test_K01_05_K07_06_K18_03_grid_direction_agrees_with_archived_classes(tmp_path, up, down):
    check_invalid_change(
        tmp_path / "调换方向",
        f"json_set(result,'$.stats.increase',{up},'$.stats.decrease',{down})",
    )


@pytest.mark.parametrize("area", ["4e-06", "5e-06", "6e-06"])
def test_K01_05_K07_06_K18_03_restore_the_two_recorded_rounding_methods(area):
    from sa_data.change_review import verify_saved_classes

    # Three 1.5e-6 square metre cells round differently in the two writers.
    stats = {"stable": 3, "increase": 1, "decrease": 1, "invalid": 3, "pixelArea": 1.5e-6}
    text = (
        f"class,pixels,area_m2\r\nstable,3,{area}\r\n"
        "increase,1,2e-06\r\ndecrease,1,2e-06\r\ninvalid,3,5e-06\r\n"
    )
    data = BytesIO()
    with ZipFile(data, "w") as writer:
        writer.writestr("pixels.csv", text)
    with ZipFile(data) as stored:
        if area == "6e-06":
            with pytest.raises(Issue, match="integrity"):
                verify_saved_classes(stored, stats)
        else:
            verify_saved_classes(stored, stats)
