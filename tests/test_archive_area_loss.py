"""Archive B rounds areas to four and percent to three decimals. Flag false endpoints."""

import base64
import csv
import io
import zipfile

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_gis import layer
from test_lineage import run


def strip(start, width, height, y=3300000):
    x = 500000 + start
    return [[[x, y], [x + width, y], [x + width, y + height], [x, y + height], [x, y]]]


def boundary(*rectangles):
    # The east edge of the ten-metre buffer on the straight reach is E=500010.
    return [
        layer("河流", "LineString", [[[500000, 3299900], [500000, 3301000]]]),
        layer("地块", "Polygon", list(rectangles)),
    ]


def saved(path, inputs, radius=10):
    app = Service(Project(path))
    key = app.db.create()
    state = run(app, key, f"半径{radius}米缓冲区", inputs)
    first = state["current"]
    assert first["version"] == 1
    return app, key, first


def export(app, key):
    reply = execute("gis.buffer_archive", {}, [], workspace=ProjectRef(app.db.path, key))
    assert not reply.error and reply.outcome == "unchanged"
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(reply.result["archive"]))) as bundle:
        content = bundle.read("parcels.csv").decode("utf-8-sig")
        return reply, list(csv.DictReader(io.StringIO(content)))


@pytest.mark.parametrize(
    "start,width,height,field,amount,warning",
    [
        (10 - 1 / 65536, 1, 1, "covered_m2", "0.0", "覆盖面积"),
        (9 + 1 / 65536, 1, 1, "uncovered_m2", "0.0", "未覆盖面积"),
        (10 - 1 / 262144, 1, 256, "percent", "0.0", "覆盖率"),
        (9 + 1 / 262144, 1, 256, "percent", "100.0", "覆盖率"),
        (5, 1 / 256, 1 / 256, "area_m2", "0.0", "整块面积"),
        (11, 1 / 256, 1 / 256, "area_m2", "0.0", "整块面积"),
        (9.5, 1, 1, "percent", "50.0", ""),
        (9, 1, 1, "percent", "100.0", ""),
        (10, 1, 1, "percent", "0.0", ""),
        (9.75, 1, 1, "covered_m2", "0.25", ""),
    ],
)
def test_K03_01_K03_05_K18_03_archive_discloses_false_zero_or_full_coverage(
    tmp_path, start, width, height, field, amount, warning
):
    app, key, first = saved(tmp_path / "四舍五入.smartapp", boundary(strip(start, width, height)))
    reply, rows = export(app, key)
    assert len(rows) == 1 and rows[0][field] == amount
    if warning:
        assert len(reply.losses) == 1
        note = reply.losses[0]
        assert "舍入" in note and "地块“0”" in note and warning in note
        assert "1 个地块" in note and "明细" in note
        if field == "percent":
            assert ("100%" if amount == "100.0" else "0%") in note
    else:
        assert not reply.losses
    assert app.db.read(key)["current"] == first


def test_K18_03_count_each_affected_parcel_once_and_name_the_first(tmp_path):
    app, key, first = saved(
        tmp_path / "多行.smartapp",
        boundary(
            strip(9.5, 1, 1), strip(5, 1 / 256, 1 / 256, 3300002), strip(9 + 1 / 262144, 1, 256, 3300010)
        ),
    )
    reply, rows = export(app, key)
    assert [row["parcel_id"] for row in rows] == ["0", "1", "2"]
    assert len(reply.losses) == 1
    assert "2 个地块" in reply.losses[0] and "地块“1”" in reply.losses[0]
    assert export(app, key)[0] == reply and app.db.read(key)["current"] == first
