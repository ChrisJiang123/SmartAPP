"""Bind the archived layer tests to inspected coordinates, without replaying plans."""

import pytest
from replay_projection_guide import inspect, prepare


def test_K18_03_projection_archive_requires_pinned_source():
    with pytest.raises(ValueError, match="摘要"):
        prepare(lambda _: b"changed")


@pytest.mark.parametrize("source,code,x,y", [(4490, 4547, 114.31, 30.54), (4326, 32756, 151.21, -33.87)])
def test_K18_03_K02_02_source_bounds_drive_real_zone_selection(source, code, x, y):
    raw = f"id,x,y\n001,{x},{y}\n002,{x + 0.01},{y + 0.01}\n".encode()
    info = inspect(raw, source=source)
    suggestion = info["projection"]
    assert suggestion["source"] == source and suggestion["bounds"] == [x, y, x + 0.01, y + 0.01]
    assert not suggestion["embedded"] and suggestion["candidate"]["epsg"] == code
    assert "check_id" not in info


def test_K18_03_K02_02_conflicting_declared_projection_does_not_offer_candidate():
    from test_buffer_guide import layers

    with pytest.raises(ValueError, match="source_conflict"):
        inspect(layers(4326)[1].content.encode(), "parcels", source=4490)
    with pytest.raises(ValueError, match="empty"):
        inspect(
            b'{"type":"FeatureCollection","crs":{"type":"name","properties":{"name":"EPSG:4326"}},"features":[]}',
            "parcels",
            source=4490,
        )
