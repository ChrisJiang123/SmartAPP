"""Compare the five archived display lines to the current raw square-metre totals."""

from typing import get_args

import pytest
from sa_agent import area_units, distance
from sa_tools.registry import execute
from test_declared_buffer import school

from tools import replay_migrated


def test_K18_03_pinned_unit_tests_execute_on_the_public_parsers():
    suite = replay_migrated.SUITES["test_unit_parsing.py"]
    assert suite.old == "from smartgis import area_units, distance"
    assert suite.new == "from sa_agent import area_units, distance"
    assert suite.digest == "aac73b92524b434147bac54733310acd0eaf647821990419cfda58651493a37c"
    assert set(get_args(area_units.AreaUnit)) == set(area_units.CHOICES)


@pytest.mark.parametrize("term", ["m^2", "ha", "亩", "平方千米", "km2", "平方米", "平方公里"])
def test_K18_03_keep_the_unit_position_and_surrounding_clauses(term):
    words = "学校300米,按" + term + "显示"
    result, unit = area_units.extract(words)
    assert unit and result == "学校300米,按,显示"
    stripped, other = area_units.extract(words, whole_clause=True)
    assert unit == other and stripped == "学校300米,"


@pytest.mark.parametrize("term", ["一百二米", "1/2公里", "半公里半", "一千零零八米"])
def test_K18_03_ambiguous_distance_has_a_specific_explanation(term):
    with pytest.raises(ValueError, match="歧义"):
        distance.normalize(term)
    with pytest.raises(distance.AreaAsDistance, match="面积或体积"):
        distance.normalize("五百平方米")


@pytest.mark.parametrize("unit", ["平方米", "公顷", "亩", "平方公里", None])
@pytest.mark.parametrize("radius", [50, 300])
def test_K18_03_balance_text_matches_all_five_raw_areas_and_the_requested_unit(unit, radius):
    q = {"unit": "m", "title": "全区核查", "side": "all", "radius": radius, "site_label": "学校"}
    if unit:
        q["area_unit"] = unit
    result = execute("gis.buffer", q, school())
    assert not result.error
    data = result.result
    lines = data["areaSummary"]
    assert len(lines) == 6
    assert lines[0] == "缓冲叠加面积核对（全部输入地块）"
    for key, line in zip(
        ("area", "zoneArea", "covered", "remaining", "outside"), lines[1:], strict=True
    ):
        assert f"{data[key]:.4f} m²" in line
        if unit and unit != "平方米":
            assert line.endswith(f"≈ {area_units.convert(data[key], unit)} {unit}")
        else:
            assert "≈" not in line
    assert data["area"] == 10000 and data["mu"] == area_units.convert(data["covered"], "亩")
