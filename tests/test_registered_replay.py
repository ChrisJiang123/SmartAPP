"""An extra world turn is not evidence that a point is in the Pacific."""

import math

import pytest
from replay_registered import CODES, HASHES, check_point, checked, probes


@pytest.mark.parametrize(
    "path",
    [
        "smartgis/projected_crs.py",
        "core/sg_crs/projected.py",
        "smartgis/vector.py",
        "tests/test_coordinate_extent.py",
    ],
)
def test_K18_03_registered_replay_requires_pinned_components(path):
    assert len(HASHES[path]) == 64
    with pytest.raises(ValueError, match=path):
        checked(path, b"changed")


def test_K02_02_K18_03_both_sides_are_checked_for_each_metric_registration():
    assert len(set(CODES)) == len(CODES) == 187
    assert set(CODES) == {
        3857,
        3395,
        3832,
        *range(4491, 4555),
        *range(32601, 32661),
        *range(32701, 32761),
    }
    for code in [3832, 3857, 4491, 4526, 4547, 32601, 32760]:
        inside, outside = probes(code)
        assert check_point(code, *inside)
        assert not check_point(code, *outside)


@pytest.mark.parametrize("sign", [-1, 1])
def test_K02_02_K18_03_pacific_wrap_does_not_authorize_extra_easting(sign):
    # EPSG:3832 longitude of origin is 150 degrees. Both sides of the
    # antimeridian have short eastings relative to that central meridian.
    for degrees in [29, 31]:
        assert check_point(3832, 6378137 * math.radians(degrees), 0)
    assert not check_point(3832, sign * 38500000, 3320000)
