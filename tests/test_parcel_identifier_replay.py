"""Compare the keys actually used by both numerical paths, not just their source tags."""

import pytest
import replay_parcel_identifiers as replay


@pytest.mark.parametrize("name", list(replay.HASHES))
def test_K18_03_identifier_reader_must_match_the_pinned_revision(name):
    with pytest.raises(ValueError, match="摘要"):
        replay.pinned(name, b"changed")


@pytest.mark.parametrize("zonal", [True, False])
def test_K18_03_implicit_fields_are_a_known_difference_only(zonal):
    for field in ["编号", "name"]:
        current = replay.current({"properties": {field: "A"}}, zonal)
        assert current == "A"
        assert replay.classify(field, zonal, None if zonal else "1", current) == "different"
        for wrong in ["B", None, "1"]:
            with pytest.raises(AssertionError):
                replay.classify(field, zonal, None if zonal else "1", wrong)
    assert replay.classify("id", zonal, "A", "A") == "same"
    with pytest.raises(AssertionError):
        replay.classify("id", zonal, "A", "B")
    with pytest.raises(AssertionError):
        replay.classify("id", zonal, "A", None)


def test_K18_03_identifier_expression_must_be_unique():
    for text in ["key=1", "one=parcel_ids.MISSING", "key=item.get('id',parcel_ids.MISSING)\n" * 2]:
        with pytest.raises(ValueError):
            replay.expression(text)
