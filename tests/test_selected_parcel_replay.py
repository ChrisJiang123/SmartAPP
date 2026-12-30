"""Check both the parcel preflight and the actual command against the selected records."""

import base64

import pytest
from test_declared_buffer import school
from test_geopackage import package


def select(raw, key="parcel_id", layer="uncovered"):
    from replay_geopackage import selected

    return selected(raw, layer, key, school()[0].content.encode())


def test_K18_03_K01_03_compare_rows_with_source_fields():
    rows = select(base64.b64decode(package().content))
    assert [row["id"] for row in rows] == ["001", "002"]
    assert [row["area"] for row in rows] == [10000, 10000]


@pytest.mark.parametrize(
    "layer,field,query",
    [("uncovered", "area_m2", "字段"), ("missing", "parcel_id", "图层"), ("uncovered", "geom", "字段")],
)
def test_K18_03_K01_03_recheck_explicit_selection(layer, field, query):
    from replay_geopackage import Disallowed

    with pytest.raises(Disallowed, match=query):
        select(base64.b64decode(package().content), field, layer)


def test_K18_03_K01_03_bad_geometry_is_rejected_after_reading_the_directory():
    from replay_geopackage import Disallowed, inspect

    raw = base64.b64decode(package("UPDATE uncovered SET geom=x'FF' WHERE fid=2;").content)
    assert inspect(raw, 4547)["candidates"] == 1
    with pytest.raises(Disallowed, match="第 2 行.*几何头"):
        select(raw)


def test_K18_03_require_original_selection_tests():
    from replay_geopackage import selection_cases

    with pytest.raises(ValueError, match="摘要"):
        selection_cases(b"other tests")
