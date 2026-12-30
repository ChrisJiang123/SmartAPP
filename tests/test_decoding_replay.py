"""A byte count alone is insufficient to prove the chosen reading."""

import hashlib

import pytest
import replay_point_table as replay
from test_survey import survey_points


@pytest.mark.parametrize("survey", [False, True])
@pytest.mark.parametrize(
    "label,alternate", [("学校", True), ("武昌", False), ("001号", False), ("S-001", False)]
)
def test_K18_03_K01_05_compare_converted_text_and_ambiguity(survey, label, alternate):
    text = (
        survey_points().replace("000,control", label + ",control", 1)
        if survey
        else (f"id,E,N,EPSG\n{label},500000,3320000,4547")
    )
    raw = text.encode("gbk")
    body = text.encode()
    expected = {
        "utf8_bytes": len(body),
        "utf8_sha256": hashlib.sha256(body).hexdigest(),
        "encoding": "GBK",
        "also_utf8": alternate,
    }
    replay.compare_decoding(raw, "gbk", survey, expected)
    for key, value in (
        ("utf8_bytes", len(body) + 1),
        ("utf8_sha256", "wrong"),
        ("encoding", "GB18030"),
        ("also_utf8", not alternate),
    ):
        with pytest.raises(AssertionError):
            replay.compare_decoding(raw, "gbk", survey, expected | {key: value})


@pytest.mark.parametrize("survey", [True, False])
def test_K18_03_malformed_bytes_reject_results_in_both_paths(survey):
    replay.compare_decoding(b"id,E,N\nx,\xff,1", "gb18030", survey, None)
    with pytest.raises(AssertionError):
        replay.compare_decoding(b"id,E,N\nx,500000,3320000", "gb18030", survey, None)
