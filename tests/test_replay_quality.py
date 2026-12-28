"""Report labeled accuracy and unexpected assumptions for the accepted set only."""

from collections import Counter

import pytest
from replay_flows import quality


def baseline():
    return [
        150,
        Counter(completed=120, blocked=30),
        Counter(user=360, default=278),
        Counter(matched=316, explicit=316, contextMatched=18, labelQuotes=25, bandQuotes=1),
        Counter(titles=120, metric=42, noSideFilter=42, separateCrs=39, noExtraFile=35),
    ]


def test_K07_03_keep_quotes_out_of_accuracy_and_check_every_origin():
    metrics = quality(*baseline())
    assert metrics["labeled"] == 334 and metrics["matched"] == 334 and metrics["quotes"] == 26
    assert metrics["unexpected"] == 0 and metrics["classified"] == 638
    assert metrics["passed"]


@pytest.mark.parametrize(
    "damage",
    ["small", "unlabeled", "no_result", "added", "missing", "bad_source", "unaccounted", "diff"],
)
def test_K07_03_no_acceptance_for_incomplete_evidence(damage):
    total, counts, origins, fields, defaults = baseline()
    if damage == "small":
        total = 149
        counts["blocked"] -= 1
    elif damage == "unlabeled":
        fields["matched"] = fields["explicit"] = fields["contextMatched"] = 0
        fields["labelQuotes"] += 334
    elif damage == "no_result":
        counts["completed"] -= 1
    elif damage == "added":
        defaults["unsupported"] = 1
    elif damage == "missing":
        fields["labelQuotes"] -= 1
    elif damage == "bad_source":
        fields["notExplicit"] = 1
    elif damage == "unaccounted":
        origins["unknown"] = 1
    else:
        fields["mismatched"] = 1
    assert not quality(total, counts, origins, fields, defaults)["passed"]
