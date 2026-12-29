"""Invalid absolute differences should never invite users to specify a GIS radius."""

import json
import math

import pytest
from sa_spec import zh
from sa_spec.models import PAIR_MAX, PAIR_MIN
from sa_tools.registry import execute
from test_cli import invoke


@pytest.mark.parametrize("command", ["rs.change", "rs.zonal"])
@pytest.mark.parametrize(
    "bad",
    [
        0,
        -1,
        True,
        math.inf,
        math.nan,
        "1",
        math.nextafter(PAIR_MIN, 0),
        math.nextafter(PAIR_MAX, math.inf),
    ],
)
def test_K07_03_K18_03_threshold_error_precedes_input_loading(command, bad):
    rejected = execute(command, {"band": 1, "threshold": bad}, [])
    assert rejected.error == "params" and not rejected.result
    assert rejected.notices == [zh.PAIR_LIMIT] and "阈值" in rejected.notices[0]
    assert "500 米" not in rejected.notices[0]


def test_K03_06_K18_03_cli_rejects_the_whole_threshold_batch_without_reading_inputs(tmp_path):
    image = tmp_path / "影像.tif"
    batch = [{"band": 1, "threshold": 1}, {"band": 1, "threshold": 0}]
    code, error = invoke("rs.change", "--dry-run", "--input", str(image), "--params", json.dumps(batch))
    assert code and error == {"error": "params", "notices": [zh.PAIR_LIMIT]}
    assert not image.exists()


def test_K07_03_K18_03_never_label_other_invalid_fields_as_thresholds():
    both = execute("rs.zonal", {"band": 0, "threshold": -1}, [])
    assert both.notices == [zh.PAIR_NUMBERS]
    extra = execute("rs.check_pair", {"band": 1, "threshold": 2}, [])
    assert extra.error == "params" and not extra.notices
    missing = execute("rs.change", {"band": 1}, [])
    assert missing.error == "params" and missing.notices == [zh.PAIR_LIMIT]
    title = execute("rs.change", {"band": 1, "threshold": 2, "title": ""}, [])
    assert title.error == "params" and not title.notices
    assert "差值超出计算范围" in zh.ERRORS["pair_overflow"]
