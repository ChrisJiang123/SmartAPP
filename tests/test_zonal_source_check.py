"""Preserve the original owners even when the grand totals are undisturbed."""

import json

import numpy as np
import pytest
from sa_agent.work import Service
from sa_data.zonal import Zonal
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import single
from test_lineage import run
from test_zonal_limits import layer

PARAMS = {"band": 1, "threshold": 20, "source": 4547}


def strips():
    a = np.full((2, 257), 100, dtype=np.uint8)
    b = a.copy()
    b[0, 255], b[1, 256] = 120, 80
    f = layer([(i, 0, i + 1, 2) for i in range(257)], 10, 10, 3)
    raw = json.loads(f.content)
    raw["features"].reverse()
    f.content = json.dumps(raw)
    return [single(a), single(b, name="后期.tif"), f]


def switch(rows):
    l, r = rows[-2:]
    assert (l["increase"], r["decrease"]) == (1, 1)
    l["increase"], l["decrease"] = 0, 1
    r["increase"], r["decrease"] = 1, 0


@pytest.mark.parametrize(
    "fault",
    [
        "id",
        "duplicate",
        "order",
        "class",
        "status",
        "shared",
        "area",
        "rate",
        "inside",
        "outside",
        "zero",
        "extent",
        "counts",
        "polygon",
        "geometry",
        "unobserved",
        "changed",
    ],
)
def test_K18_03_RS_F16_damaged_rows_with_balanced_totals(monkeypatch, fault):
    finish = Zonal.finish

    def alter(self, stats):
        result = finish(self, stats)
        rows = result["rows"]
        if fault == "id":
            rows[-1]["id"] = "P257"
        if fault == "duplicate":
            rows[-1]["id"] = rows[-2]["id"]
        if fault == "order":
            rows.reverse()
        if fault == "class":
            switch(rows)
        if fault == "status":
            rows[-1]["status"] = "no_center"
        if fault == "shared":
            rows[-1]["shared"] = result["shared"] = result["inside"]["shared"] = 1
        if fault == "area":
            rows[-2]["parcelArea"] -= 10
            rows[-1]["parcelArea"] += 10
        if fault == "rate":
            rows[-1]["validPercent"] = 0.0
        if fault == "inside":
            result["inside"]["extent"] = "partial"
        if fault == "outside":
            result["outside"]["extent"] = "full"
        if fault == "zero":
            rows[0]["changed"] = False
        if fault == "extent":
            rows[-1]["extent"] = "partial"
        if fault == "counts":
            rows[0]["stable"] -= 1
            rows[1]["stable"] += 1
        if fault == "polygon":
            result["parcels"].pop()
        if fault == "geometry":
            result["parcels"][-1]["geometry"] = result["parcels"][-2]["geometry"]
        if fault == "unobserved":
            result["unobserved"] = 2
        if fault == "changed":
            result["changed"] = 1
        return result

    monkeypatch.setattr(Zonal, "finish", alter)
    response = execute("rs.zonal", PARAMS, strips())
    assert response.error == "zonal_balance" and not response.result


def test_K18_03_zonal_window_owner_corruption_detected_before_history(tmp_path, monkeypatch):
    data = strips()
    original = [f.content for f in data]
    app = Service(Project(tmp_path / "检查.smartapp"))
    key = app.db.create()
    text = "地块源 EPSG:4547，比较两期影像，第 1 波段，阈值 20，按地块统计变化面积"
    add = Zonal.add

    def misplaced(self, x, y, classes, flags):
        add(self, x, y, classes, flags)
        if x == 256:
            self.counts[[256, 257]] = self.counts[[257, 256]]

    with monkeypatch.context() as patch:
        patch.setattr(Zonal, "add", misplaced)
        rejected = run(app, key, text, data)
    assert rejected["current"] is None
    assert "归属" in rejected["entries"][-1]["answer"]
    assert original == [f.content for f in data]
    accepted = run(app, key, text, data)["current"]
    assert accepted["version"] == 1 and accepted["stats"]["changed"] == 2
    final = accepted["zonal"]["rows"][-2:]
    assert [(r["id"], r["increase"], r["decrease"]) for r in final] == [("P255", 1, 0), ("P256", 0, 1)]
