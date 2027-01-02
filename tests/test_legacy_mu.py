"""The saved mu value refers to a different square-metre total for each analysis."""

import pytest
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_archive_area_loss import boundary, saved, strip
from test_legacy_buffer_areas import blocked, earlier
from test_parcel_lookup import BUFFER, NEAR, mapped


@pytest.mark.parametrize(
    "words,edit",
    [
        (NEAR, "json_set(result,'$.mu',999999)"),
        (NEAR, "json_set(result,'$.mu','15')"),
        (NEAR, "json_remove(result,'$.mu')"),
        (BUFFER, "json_set(result,'$.mu',45)"),
        (BUFFER, "json_set(result,'$.mu',json('false'))"),
        (BUFFER + "，按公顷显示", "json_set(result,'$.mu',json_extract(result,'$.displayArea'))"),
    ],
)
def test_K01_05_K07_06_K18_03_invalid_mu_blocks_the_saved_version(tmp_path, words, edit):
    app, key, first = mapped(tmp_path / "面积单位.smartapp", words)
    if words == NEAR:
        assert first["area"] == 10000 and first["mu"] == 15
    else:
        assert first["area"] == 30000 and first["mu"] == 29.680812
    earlier(app, key, edit)
    blocked(app, key)


@pytest.mark.parametrize(
    "start,mu",
    [(10, 0), (9.5, 0.00075), (10 - 1 / 262144, 5.72205e-9)],
)
def test_K01_05_K07_06_K18_03_old_mu_preserves_partial_coverage(tmp_path, start, mu):
    app, key, first = saved(tmp_path / "微小覆盖.smartapp", boundary(strip(start, 1, 1)))
    assert first["mu"] == mu
    earlier(app, key)
    assert app.state(key, strict_result=True)["current"] == first
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
    earlier(app, key, "json_set(result,'$.mu',0)" if mu else "json_set(result,'$.mu',json('false'))")
    blocked(app, key)
