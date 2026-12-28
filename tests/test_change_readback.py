"""Archive B change delivery checks. Inject faults after the array checks have passed."""

from zipfile import ZipFile

import pytest
from sa_tools.registry import execute
from test_change import Q, pair
from test_zonal import PARAMS, parcels


@pytest.mark.parametrize(
    "entry",
    ["difference.tif", "change.tif", "validity.csv", "pixels.csv", "zonal.csv", "zonal_balance.csv"],
)
@pytest.mark.parametrize("fault", ["omit", "truncate", "swap"])
def test_K18_03_K01_05_verify_final_change_artifact(monkeypatch, entry, fault):
    original = ZipFile.writestr
    injected = []

    def alter(self, name, data, *args, **kwargs):
        if getattr(name, "filename", name) == entry:
            injected.append(entry)
            if fault == "omit":
                return None
            if fault == "truncate":
                data = data[:3]
            elif entry.endswith(".tif"):
                data = data[:-1] + bytes([data[-1] ^ 1])
            else:
                rows = data.splitlines(keepends=True)
                rows[1:3] = reversed(rows[1:3])
                data = data[:0].join(rows)
        return original(self, name, data, *args, **kwargs)

    monkeypatch.setattr(ZipFile, "writestr", alter)
    regions = parcels([(0, -20, 15, 0), (15, -20, 40, 0)])
    report = execute("rs.zonal", PARAMS, [regions, *pair()])
    assert injected == [entry]
    assert report.error == "integrity" and not report.result


def test_K18_03_independent_of_writer(monkeypatch):
    from sa_data import zonal

    write = zonal.csv_bytes

    def flip(names, rows):
        return write(names, (list(reversed(row)) for row in rows))

    monkeypatch.setattr(zonal, "csv_bytes", flip)
    assert execute("rs.change", Q, pair()).outcome == "changed"
    regions = parcels([(0, -20, 15, 0), (15, -20, 40, 0)])
    report = execute("rs.zonal", PARAMS, [regions, *pair()])
    assert report.error == "integrity" and not report.result
