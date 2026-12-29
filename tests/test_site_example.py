"""Synthetic targets remain synthetic through field selection, recalculation and export."""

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
from test_csv_points import table
from test_gis import Q, files, layer
from test_lineage import run
from test_site_columns import SELECTION


@pytest.fixture
def sample_sites(monkeypatch):
    # Use an independent synthetic pair instead of copying any archive records.
    points = [["A", 500000.0, 3300000.0], ["B", 500100.0, 3300100.0]]
    raw = json.dumps(points, separators=(",", ":")).encode()
    monkeypatch.setattr(sample, "SITE_DIGEST", hashlib.sha256(raw).hexdigest())
    return points


def mapped():
    return table(
        "备注,纵距,测站编码,横距,EPSG\n忽略,3300100,B,500100,4547\n备注,3300000,A,500000.0,4547",
        **SELECTION,
    )


@pytest.mark.parametrize("command", ["gis.buffer", "gis.near"])
def test_K18_03_K01_04_recognize_the_exact_pair_only(command, sample_sites):
    _, parcel = files()
    targets = layer("水源", "Point", [[e, n] for _, e, n in sample_sites])
    doc = json.loads(targets.content)
    for feature, (key, _, _) in zip(doc["features"], sample_sites, strict=True):
        feature["id"] = key
    targets.content = json.dumps(doc)
    for source in (targets, mapped()):
        reply = execute(command, Q, [source, parcel])
        assert not reply.error
        assert reply.result["siteExample"] is True and reply.result["demo"] is True
        assert any("示例" in text and "点" in text for text in reply.notices)
    for xy in ([500100, 3300101], [500101, 3300100]):
        doc["features"][1]["geometry"]["coordinates"] = xy
        targets.content = json.dumps(doc)
        response = execute(command, Q, [targets, parcel])
        assert not response.error and not response.result.get("demo")
    doc["features"][1]["geometry"]["coordinates"] = [500100, 3300100]
    doc["features"][0]["id"] = "C"
    targets.content = json.dumps(doc)
    assert not execute(command, Q, [targets, parcel]).result.get("siteExample")


def test_K18_03_K01_04_mapped_points_keep_warning_after_reopen_and_export(tmp_path, sample_sites):
    project = Project(tmp_path / "点表.smartapp")
    service = Service(project)
    key = project.create()
    raw = mapped()
    initial = run(service, key, "缓冲区分析，半径 500 米", [raw, files()[1]])
    assert initial["current"]["demo"] and "示例" in initial["entries"][-1]["answer"]
    latest = run(Service(project), key, "改成 800 米")["current"]
    assert latest["siteExample"] and latest["demo"]
    ref = ProjectRef(project.path, key)
    assert all(row["demo"] for row in ref.trace(None))
    assert project.files(latest["dataset"])[0][0].content == raw.content
    reply = execute("gis.buffer_archive", {}, [], workspace=ref)
    assert not reply.error
    with ZipFile(io.BytesIO(base64.b64decode(reply.result["archive"]))) as z:
        assert "示例" in z.read("sample.txt").decode("utf-8-sig")
    assert not execute("project.audit", {}, [], workspace=ref).error
