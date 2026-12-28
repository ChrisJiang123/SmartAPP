"""Expected field values and their sources are judged independently."""

import json
from collections import Counter

from replay_flows import check_fields

from tools.replay_nlu import replay


def test_K07_03_count_each_labeled_parameter_exactly_once():
    expected = {"values": {"band": 1, "threshold": 3.5, "source": 4547}, "missing": ["source"]}
    result = {
        "query": {"band": 1, "threshold": 3.5, "source": 4547, "title": "北区"},
        "origins": {
            "band": {"source": "user", "turn": 1},
            "threshold": {"source": "user", "turn": 1},
            "source": {"source": "user", "turn": 2},
        },
    }
    stats = Counter()
    assert check_fields(expected, result, stats)
    assert stats == {"matched": 3, "explicit": 3, "followup": 1}
    result["query"]["band"] = True
    result["origins"]["threshold"] = {"source": "default"}
    result["origins"]["source"]["turn"] = 1
    stats = Counter()
    assert not check_fields(expected, result, stats)
    assert stats == {"matched": 2, "mismatched": 1, "explicit": 2, "notExplicit": 1, "premature": 1}
    assert "北区" not in str(stats)


def test_K07_03_equal_number_not_boolean_and_escaped_duplicates_rejected():
    import pytest

    line = {
        "id": "one",
        "ask": "比较两期影像，第1层，阈值5",
        "expect": {"goal": "raster", "behavior": "plan", "values": {"band": True, "threshold": 5.0}},
    }
    assert replay([json.dumps(line)])["counts"] == {"wrong_value": 1}
    line["expect"]["values"]["band"] = 1
    raw = json.dumps(line)
    assert replay([raw])["counts"] == {"matched": 1}
    with pytest.raises(ValueError):
        replay([raw.replace('"band": 1', '"band": 2,"b\\u0061nd": 1')])
