"""Malformed outlines must not reach a saved change-map preview or download."""

import pytest
from test_legacy_zone_rows import check_broken, unstamped, zone_map

RING = [[500010, 3320990], [500030, 3320990], [500030, 3321000], [500010, 3321000], [500010, 3320990]]


@pytest.mark.parametrize(
    "geometry",
    [
        None,
        {},
        {"type": "Point", "coordinates": RING[0]},
        {"type": "Polygon", "coordinates": []},
        {"type": "Polygon", "coordinates": [[]]},
        {"type": "Polygon", "coordinates": [RING[:-1]]},
        {"type": "Polygon", "coordinates": [[RING[i] for i in (0, 2, 1, 3, 4)]]},
        {"type": "Polygon", "coordinates": [[*RING[:1], [500041, 3320990], *RING[2:]]]},
        {"type": "Polygon", "coordinates": [[*RING[:1], ["500030", 3320990], *RING[2:]]]},
        {"type": "Polygon", "coordinates": [[*RING[:1], [500030, 3320990, 3], *RING[2:]]]},
        {"type": "MultiPolygon", "coordinates": [[RING], []]},
        {"type": "MultiPolygon", "coordinates": [[RING], [RING]]},
    ],
)
def test_K01_05_K07_06_K18_03_block_invalid_clipped_drawing(tmp_path, geometry):
    def edit(zone):
        zone["parcels"][-2]["geometry"] = geometry

    check_broken(tmp_path / "损坏分区.smartapp", edit)


@pytest.mark.parametrize(
    "extent",
    [
        None,
        [500000, 3320980, 500040],
        [500000, 3320980, 500040, 3321000, 42],
        [500000, 3320980, 500000, 3321000],
        [500000, 3320980, 500040, 3320999],
        [500000, 3321000, 500040, 3320980],
        [False, 3320980, 500040, 3321000],
    ],
)
def test_K01_05_K07_06_K18_03_keep_outlines_inside_a_real_grid(tmp_path, extent):
    import json
    from contextlib import closing

    app, key, _ = zone_map(tmp_path / "图框.smartapp")
    body = json.loads(unstamped(app, key, lambda _: None))
    body["extent"] = extent
    with closing(app.db.connect()) as db, db:
        db.execute("UPDATE versions SET result=? WHERE chat=?", (json.dumps(body), key))
    assert app.state(key, strict_result=True)["current"]["unavailable"]


def test_K01_05_K07_06_K18_03_keep_closed_rings_on_grid_edges(tmp_path):
    app, key, original = zone_map(tmp_path / "图边.smartapp")
    assert original["zonal"]["parcels"][-2]["geometry"]["coordinates"] == [RING]
    unstamped(app, key, lambda _: None)
    assert app.state(key, strict_result=True)["current"] == original
