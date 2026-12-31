"""A positive projected area is not zero, even without a second display unit."""

import pytest
from sa_spec.area import summary
from sa_tools.registry import execute
from test_gis import layer


@pytest.mark.parametrize("unit", [None, "平方米", "公顷", "平方公里", "亩"])
@pytest.mark.parametrize("offset", [10, 500])
def test_K03_01_K18_03_default_square_metres_do_not_erase_a_small_area(unit, offset):
    x, y = 500000 + offset, 3300000
    side = 1 / 256
    ring = [[x, y], [x + side, y], [x + side, y + side], [x, y + side], [x, y]]
    inputs = [layer("学校", "Point", [[500000, y]]), layer("地块", "Polygon", [[ring]])]
    query = {"unit": "m", "title": "小面积复查", "side": "all", "radius": 300, "site_label": "学校"}
    if unit:
        query["area_unit"] = unit
    reply = execute("gis.buffer", query, inputs)
    assert not reply.error
    data = reply.result
    # The near square is entirely within the buffer. The far one is entirely outside.
    assert data["area"] == 1 / 65536
    assert data["covered"] == (0 if offset == 500 else 1 / 65536)
    assert data["remaining"] == (1 / 65536 if offset == 500 else 0)
    for key, index in [("area", 1), ("covered", 3), ("remaining", 4)]:
        expected = "1.52588e-05" if data[key] else "0.0000"
        assert f"{expected} m²" in data["areaSummary"][index]
        assert ("≈" in data["areaSummary"][index]) == (unit not in (None, "平方米"))


@pytest.mark.parametrize("unit", [None, "平方米", "公顷", "平方公里", "亩"])
def test_K18_03_every_small_ledger_amount_is_kept(unit):
    # In both the parcels and the buffer, exactly half the area coincides.
    lines = summary(1 / 32768, 1 / 32768, 1 / 65536, 1 / 65536, 1 / 65536, unit)
    for line, raw in zip(lines[1:], ["3.05176e-05"] * 2 + ["1.52588e-05"] * 3, strict=True):
        assert f"{raw} m²" in line
