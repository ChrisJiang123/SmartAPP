"""Validate legacy unit declarations before scaling any desktop cell."""

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_legacy_buffer_areas import blocked, earlier
from test_parcel_lookup import BUFFER, NEAR, mapped

MU = BUFFER + "，按亩显示"


@pytest.mark.parametrize(
    "words,edit",
    [
        (MU, "json_set(result,'$.displayFactor',1)"),
        (MU, "json_set(result,'$.displayFactor','0.0015')"),
        (MU, "json_set(result,'$.displayUnit','公顷')"),
        (MU, "json_set(result,'$.displayArea',45)"),
        (MU, "json_remove(result,'$.displayArea')"),
        (MU, "json_remove(result,'$.displayFactor')"),
        (MU, "json_remove(result,'$.displayUnit')"),
        (MU, "json_remove(result,'$.query.area_unit')"),
        (MU, "json_set(result,'$.query.area_unit','公斤','$.displayUnit','公斤')"),
        (MU, "json_set(result,'$.query.area_unit',json('[]'),'$.displayUnit',json('[]'))"),
        (BUFFER + "，按平方米显示", "json_set(result,'$.displayFactor',json('true'))"),
        (BUFFER, "json_set(result,'$.displayFactor',1,'$.displayUnit','亩')"),
        (NEAR, "json_set(result,'$.query.area_unit','亩','$.displayUnit','亩','$.displayArea',15)"),
    ],
)
def test_K01_05_K07_06_K18_03_old_map_cannot_mislabel_square_metres(tmp_path, words, edit):
    app, key, _ = mapped(tmp_path / "异常换算.smartapp", words)
    earlier(app, key, edit)
    blocked(app, key)


@pytest.mark.parametrize(
    "unit,factor", [("亩", 0.0015), ("公顷", 0.0001), ("平方公里", 0.000001), ("平方米", 1)]
)
@pytest.mark.parametrize("has_factor", [True, False])
def test_K01_05_K07_06_K18_03_original_units_before_and_after_factor(tmp_path, unit, factor, has_factor):
    app, key, first = mapped(tmp_path / "已有换算.smartapp", BUFFER + "，按" + unit + "显示")
    assert first["displayUnit"] == unit and first["displayFactor"] == factor
    assert first["displayArea"] == first["covered"] * factor != first["area"] * factor
    if has_factor:
        earlier(app, key)
    else:
        # The earliest unit-aware layout stored only the unit and the converted number.
        earlier(app, key, "json_remove(result,'$.displayFactor','$.areaSummary')")
        del first["displayFactor"], first["areaSummary"]
    assert app.state(key, strict_result=True)["current"] == first
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
