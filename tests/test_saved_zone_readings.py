"""The project and the matching stored change archive must tell the same story."""

from contextlib import closing

import pytest
from sa_spec.models import Issue
from test_legacy_zone_rows import check_broken, unstamped, zone_map
from test_saved_zone_tables import swap_measurements


def test_K01_05_K07_06_K18_03_block_swapped_observations_on_reopen(tmp_path):
    check_broken(tmp_path / "读数互换.smartapp", swap_measurements)


@pytest.mark.parametrize("fault", ["missing", "invalid", "truncated"])
def test_K01_05_K07_06_K18_03_no_archived_table_means_unverified_readings(tmp_path, fault):
    app, key, item = zone_map(tmp_path / "损坏文件.smartapp")
    unstamped(app, key, lambda _: None)
    assert app.state(key, strict_result=True)["current"] == item
    with closing(app.db.connect()) as db, db:
        if fault == "missing":
            db.execute("DELETE FROM rasters WHERE sha256=?", (item["rasterId"],))
        elif fault == "invalid":
            db.execute("UPDATE rasters SET content=? WHERE sha256=?", (b"unreadable", item["rasterId"]))
        else:
            db.execute(
                "UPDATE rasters SET content=substr(content,1,120) WHERE sha256=?", (item["rasterId"],)
            )
    assert app.state(key, strict_result=True)["current"]["unavailable"]
    with pytest.raises(Issue, match="integrity"):
        app.db.raster(key, 1, archive=True)


def test_K01_05_K07_06_K18_03_map_only_reads_csv_members(tmp_path, monkeypatch):
    from zipfile import ZipFile

    app, key, original = zone_map(tmp_path / "核对表格.smartapp")
    unstamped(app, key, lambda _: None)
    calls = []
    opener = ZipFile.open

    def watch(self, name, *args, **kwargs):
        calls.append(name)
        return opener(self, name, *args, **kwargs)

    monkeypatch.setattr(ZipFile, "open", watch)
    assert app.state(key, strict_result=True)["current"] == original
    assert calls == ["zonal.csv", "zonal_balance.csv"]
