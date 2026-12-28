"""Validate contextual values separately from explicitly labeled numeric answers."""

from collections import Counter

import pytest
from replay_flows import check_fields


def pair():
    context = {
        "goal": "vector",
        "values": {},
        "sites_format": "csv",
        "extra_output": "uncovered.gpkg",
        "sources": {"epsg": "共用投影约定", "source": "共用投影约定"},
    }
    options = {"export_uncovered": True, "shared_crs": True, "site_label": "学校", "sites_format": "csv"}
    return context, {
        "query": options,
        "origins": {
            k: {"value": v, "source": "user", "quote": "学校" if k == "site_label" else "明确要求"}
            for k, v in options.items()
        },
    }


def test_K07_03_track_context_without_counting_names_as_independent_labels():
    context, result = pair()
    counts = Counter()
    assert check_fields(context, result, counts)
    assert counts == {"contextMatched": 3, "labelQuotes": 1}


@pytest.mark.parametrize("key", ["shared_crs", "export_uncovered", "sites_format", "site_label"])
@pytest.mark.parametrize("damage", ["value", "origin", "query"])
def test_K07_03_context_reject_missing_and_inconsistent_fields(key, damage):
    context, result = pair()
    if damage == "origin":
        result["origins"][key]["source"] = "default"
    elif damage == "query":
        del result["query"][key]
    else:
        result["origins"][key]["value"] = 1 if key in {"export_uncovered", "shared_crs"} else "别的值"
    counts = Counter()
    assert not check_fields(context, result, counts)
    assert counts["contextMismatch"] == 1


@pytest.mark.parametrize("key", ["shared_crs", "export_uncovered", "sites_format"])
def test_K07_03_no_unrequested_context(key):
    context, result = pair()
    del context[{"shared_crs": "sources", "export_uncovered": "extra_output"}.get(key, key)]
    assert not check_fields(context, result, Counter())


@pytest.mark.parametrize(
    "words,ok",
    [("B04 和 B08", True), ("B040 和 B08", False), ("B04", False), ("B08", False), ("", False)],
)
def test_K07_03_band_pair_needs_both_labels_in_quote(words, ok):
    known = {"goal": "raster_ndvi", "values": {}}
    result = {
        "query": {"named_pair": True},
        "origins": {"named_pair": {"quote": words, "value": True, "source": "user"}},
    }
    stats = Counter()
    assert check_fields(known, result, stats) is ok
    assert stats == {"bandQuotes" if ok else "contextMismatch": 1}
