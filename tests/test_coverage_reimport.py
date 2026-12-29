"""Lossless raw identifiers when using a full-coverage download as the next input."""

import base64
import csv
import hashlib
import io
import json
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient
from sa_server.api import create_app
from sa_spec.models import File
from test_coverage_export import covered
from test_gis import layer
from test_lineage import run


def original_layers(prefix, reverse):
    ids = [prefix + "1", "'" + prefix + "1", "''" + prefix + "1", "0001", "单'引号"]
    coords = []
    for i in range(len(ids)):
        e, n = 501000 + 3 * i, 3320000
        coords.append([[[e, n], [e + 1, n], [e + 1, n + 1], [e, n + 1], [e, n]]])
    data = layer("地块", "Polygon", coords)
    raw = json.loads(data.content)
    for key, row in zip(ids, raw["features"], strict=True):
        row["id"] = key
    data.content = json.dumps(raw, ensure_ascii=False)
    site = 501000 + 3 * (len(ids) - 1) if reverse else 501000
    return ids, layer("学校", "Point", [[site, 3320000]]), data


def download(service, client, key):
    info = run(service, key, "下载第1版的缓冲区成果包")["entries"][-1]["bufferBundle"]
    response = client.get(f"/api/chats/{key}/version/1/buffer", params={"sha256": info["sha256"]})
    assert response.status_code == 200
    assert hashlib.sha256(response.content).hexdigest() == info["sha256"]
    with ZipFile(io.BytesIO(response.content)) as package:
        return package.read("coverage.gpkg"), package.read("parcels.csv")


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@"])
@pytest.mark.parametrize("reverse", [False, True])
def test_K01_02_K01_05_K18_03_layer_roundtrip_preserves_raw_ids_and_escaped_csv(
    tmp_path, prefix, reverse
):
    ids, site, original = original_layers(prefix, reverse)
    url = "http://testserver"
    auth = {"authorization": "Bearer local-test"}
    api = create_app(tmp_path, url, "local-test")
    service = api.state.service
    message = "学校周边300米缓冲区"
    with TestClient(api, headers=auth) as client:
        k = service.db.create()
        first = run(service, k, message, [site, original])["current"]
        assert first["count"] == len(ids) and [r["id"] for r in first["rows"]] == ids
        package, expected = download(service, client, k)
        assert [r[0] for r in covered(package)] == ids
        csv_rows = list(csv.reader(io.StringIO(expected.decode("utf-8-sig"))))
        assert [r[0] for r in csv_rows[1:]] == ["'" + key for key in ids[:3]] + ids[3:]
        doc = File(name="覆盖.gpkg", content=base64.b64encode(package).decode())
        second = service.db.create()
        check = run(service, second, message, [site, doc])
        assert check["pending"] and check["entries"][-1]["choiceKind"] == "gpkg_id"
    api = create_app(tmp_path, url, "local-test")
    service = api.state.service
    with TestClient(api, headers=auth) as client:
        state = run(service, second, "使用编号“parcel_id”")
        value = state["current"]
        assert value["count"] == len(ids) and [r["id"] for r in value["rows"]] == ids
        again, actual = download(service, client, second)
        assert actual == expected and [r[0] for r in covered(again)] == ids
        assert download(service, client, second) == (again, actual)
        trace = run(service, second, "查看来源")["entries"][-1]["lineage"][0]["sources"]
        source = next(row for row in trace if row["name"] == doc.name)
        assert source["sha256"] == hashlib.sha256(package).hexdigest()
        assert source["gpkg_layer"] == "coverage" and source["gpkg_id"] == "parcel_id"
