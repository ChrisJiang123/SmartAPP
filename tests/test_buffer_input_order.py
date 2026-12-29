"""Match the input sequence for split ledgers and retain earlier SmartApp projects."""

import base64
import csv
import io
from zipfile import ZipFile

import pytest
from sa_agent import work
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_gis import Q, box, layer
from test_lineage import run


def ordered_files():
    parcels = layer("地块", "Polygon", [box(500400), box(500000), box(500200)])
    return [layer("水源", "Point", [[500000, 3300000]]), parcels]


def archive_ids(app, key, version):
    result = execute(
        "gis.buffer_archive", {"version": version}, [], workspace=ProjectRef(app.db.path, key)
    )
    assert not result.error, result.error
    with ZipFile(io.BytesIO(base64.b64decode(result.result["archive"]))) as package:
        table = package.read("parcels.csv").decode("utf-8-sig")
    return [row["parcel_id"] for row in csv.DictReader(io.StringIO(table))]


@pytest.mark.parametrize(
    ("side", "expected"), [("all", ["0", "1", "2"]), ("east", ["0", "2"]), ("west", ["1"])]
)
def test_K18_03_K01_05_order_of_the_selected_input_parcels(side, expected):
    result = execute("gis.buffer", dict(Q, side=side), ordered_files()).result
    assert [row["id"] for row in result["rows"]] == expected
    assert result["rowOrder"] == "source"
    assert [row["id"] for row in execute("gis.near", Q, ordered_files()).result["rows"]] == [
        "1",
        "2",
        "0",
    ]


def test_K01_05_K18_03_old_and_new_orders_in_the_same_history(monkeypatch, tmp_path):
    path = tmp_path / "历史顺序.smartapp"
    app = work.Service(Project(path))
    key = app.db.create()

    def legacy(name, *args, **kwargs):
        reply = execute(name, *args, **kwargs)
        if name == "gis.buffer":
            reply.result.pop("rowOrder", None)
            reply.result["rows"].sort(key=lambda row: (row["distance"], row["id"]))
        return reply

    with monkeypatch.context() as old:
        old.setattr(work, "execute", legacy)
        first = run(app, key, "半径500米缓冲区", ordered_files())["current"]
    assert "rowOrder" not in first and first["version"] == 1
    app = work.Service(Project(path))
    assert archive_ids(app, key, 1) == ["1", "2", "0"]
    second = run(app, key, "半径改为300米")["current"]
    assert second["rowOrder"] == "source" and second["version"] == 2
    assert archive_ids(app, key, 2) == ["0", "1", "2"]
    assert run(app, key, "撤销")["current"] == first
    assert archive_ids(app, key, 1) == ["1", "2", "0"]
    assert archive_ids(app, key, 2) == ["0", "1", "2"]
