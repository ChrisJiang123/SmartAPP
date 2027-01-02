"""An arithmetically sound zone can still be drawn over a different parcel."""

import pytest
from test_legacy_zone_rows import check_broken, parcel, unstamped, zone_map


@pytest.mark.parametrize("swap", ["outline", "label", "before", "translated"])
def test_K01_05_K07_06_K18_03_projected_outline_must_match_its_input(tmp_path, swap):
    def edit(zone):
        first, second = zone["parcels"][-2:]
        assert (first["id"], second["id"]) == ("5", "6")
        if swap == "translated":
            for point in first["geometry"]["coordinates"][0]:
                point[0] -= 1
        elif swap == "before":
            first["geometry"] = second["geometry"]
        else:
            key = "geometry" if swap == "outline" else "id"
            first[key], second[key] = second[key], first[key]

    check_broken(tmp_path / "相邻地块.smartapp", edit)


@pytest.mark.parametrize("edit", ["turn", "reverse", "order"])
def test_K01_05_K07_06_K18_03_same_shape_can_start_at_another_vertex(tmp_path, edit):
    def change(zone):
        ring = zone["parcels"][-2]["geometry"]["coordinates"][0]
        if edit == "turn":
            ring[:] = ring[1:] + [ring[1]]
        elif edit == "reverse":
            ring.reverse()
        else:
            zone["parcels"].reverse()

    app, key, _ = zone_map(tmp_path / "原地块.smartapp")
    unstamped(app, key, change)
    assert app.state(key, strict_result=True)["current"]["zonal"]["rows"][5]["area"] == 100
    for label, expected in (("5", 100), ("6", None)):
        result = parcel(app, key, parcel_id=label, change_only=True)
        assert not result.error and result.result["zone"]["area"] == expected
    assert app.db.raster(key, 1, archive=True)
