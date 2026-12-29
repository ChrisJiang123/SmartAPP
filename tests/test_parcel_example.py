"""Archive example polygons are evidence only when every identifier and geometry matches."""

import base64
import hashlib
import io
import json
from zipfile import ZipFile

import pytest
from sa_agent.work import Service
from sa_data import sample
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_gis import Q, files
from test_lineage import run


@pytest.fixture
def marked(monkeypatch):
    point, parcel = files()
    signature = [
        [str(i), e, 3300000.0, e + 100, 3300100.0] for i, e in enumerate([500500.0, 500700.0, 499000.0])
    ]
    raw = json.dumps(signature, separators=(",", ":")).encode()
    monkeypatch.setattr(sample, "PARCEL_DIGESTS", {3: hashlib.sha256(raw).hexdigest()})
    doc = json.loads(parcel.content)
    doc["features"].reverse()
    for feature in doc["features"]:
        feature["geometry"]["coordinates"][0].reverse()
    parcel.content = json.dumps(doc)
    return [point, parcel]


@pytest.mark.parametrize("route", ["gis.buffer", "gis.near", "data.parcel_check", "data.check"])
def test_K01_04_K18_03_order_and_winding_do_not_change_origin(marked, route):
    _, parcel = marked
    if route.startswith("data."):
        report = execute(route, {}, [parcel])
        assert report.result["layers"][0]["parcelExample"]
    else:
        report = execute(route, Q, marked)
        assert report.result["demo"] and report.result["parcelExample"]
        assert not report.result.get("siteExample")
    assert any("地块" in s and "示例" in s for s in report.notices)


@pytest.mark.parametrize("fault", ["id", "corner", "count", "split"])
def test_K01_04_K18_03_envelope_alone_does_not_justify_a_match(marked, fault):
    parcel = marked[1]
    doc = json.loads(parcel.content)
    item = doc["features"][1]
    ring = item["geometry"]["coordinates"][0]
    if fault == "corner":
        ring[2][0] -= 10
    elif fault == "split":
        ring.insert(2, [500750, 3300050])
    elif fault == "id":
        item["id"] = "other"
    else:
        doc["features"].pop()
    parcel.content = json.dumps(doc)
    reply = execute("gis.buffer", Q, marked)
    assert not reply.error and not reply.result.get("demo")


def test_K01_04_K18_03_mixed_project_persists_the_specific_role(tmp_path, marked):
    app = Service(Project(tmp_path / "示例地块.smartapp"))
    key = app.db.create()
    current = run(app, key, "半径 500 米缓冲区", marked)
    assert "地块" in current["entries"][-1]["answer"] and "示例" in current["entries"][-1]["answer"]
    assert run(app, key, "改为 800 米")["current"]["parcelExample"]
    ref = ProjectRef(app.db.path, key)
    assert all(row["parcelExample"] and row["demo"] for row in ref.trace(None))
    pack = execute("gis.buffer_archive", {}, [], workspace=ref)
    assert not pack.error
    with ZipFile(io.BytesIO(base64.b64decode(pack.result["archive"]))) as z:
        text = z.read("sample.txt").decode("utf-8-sig")
        assert "地块" in text and "示例" in text and "目标点" not in text


@pytest.mark.parametrize("damage", [False, True])
def test_K18_03_K01_05_zonal_archive_marks_only_the_sample_layer(monkeypatch, damage):
    from test_change import pair
    from test_zonal import PARAMS, parcels

    raw = json.dumps([["0", 500000.0, 3320980.0, 500040.0, 3321000.0]], separators=(",", ":")).encode()
    monkeypatch.setattr(sample, "PARCEL_DIGESTS", {1: hashlib.sha256(raw).hexdigest()})
    original = ZipFile.writestr

    def write(self, name, body, *args, **kwargs):
        if damage and getattr(name, "filename", name) == "sample.txt":
            body = b""
        return original(self, name, body, *args, **kwargs)

    monkeypatch.setattr(ZipFile, "writestr", write)
    result = execute("rs.zonal", PARAMS, [*pair(), parcels([(0, -20, 40, 0)])])
    if damage:
        assert result.error == "integrity" and not result.result
        return
    assert not result.error and result.result["demo"] and result.result["parcelExample"]
    assert any("地块" in note and "示例" in note for note in result.notices)
    with ZipFile(io.BytesIO(base64.b64decode(result.result["archive"]))) as z:
        assert "地块" in z.read("sample.txt").decode("utf-8-sig")
