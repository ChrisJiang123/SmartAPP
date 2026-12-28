"""Keep text identifiers distinct across the local result, CSV and saved history."""

import base64
import csv
import io
import json
from zipfile import ZipFile

import pytest
from sa_agent.work import Service
from sa_data import result_archive
from sa_spec.models import File
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_gis import box, layer
from test_lineage import run


def open_case(tmp_path, keys, survey):
    svc = Service(Project(tmp_path / "编号.smartapp"))
    k = svc.db.create()
    if survey:
        src = io.StringIO(newline="")
        w = csv.writer(src)
        w.writerow(["id", "role", "e", "n", "h", "ref_e", "ref_n", "ref_h"])
        for i, key in enumerate(["C1", "C2", "C3", *keys]):
            e, n = 500000 + i * 10, 3320000 + (i * i % 7) * 10
            w.writerow([key, "control" if i < 3 else "check", e, n, 5, e + 1, n + 2, 6])
        files = [
            File(name="检查.csv", content=base64.b64encode(src.getvalue().encode("utf-8-sig")).decode())
        ]
        words = "求四参数，EPSG:4547，椭球高"
    else:
        faces = layer("地块", "Polygon", [box(500000 + i * 120) for i in range(len(keys))])
        data = json.loads(faces.content)
        for feature, key in zip(data["features"], keys, strict=True):
            feature["id"] = key
        faces.content = json.dumps(data)
        files = [layer("点位", "Point", [[500002, 3300002]]), faces]
        words = "半径10米缓冲区"
    first = run(svc, k, words, files)["current"]
    assert first
    assert [r["id"] for r in first["rows"] if not survey or r["role"] == "check"] == keys
    return svc, k, ProjectRef(svc.db.path, k)


@pytest.mark.parametrize("prefix", ["=", "+", "-", "@"])
@pytest.mark.parametrize("survey", [True, False])
def test_K18_03_csv_ids_chat_and_reopen(tmp_path, prefix, survey):
    keys = [prefix + "10", "'" + prefix + "10", "''" + prefix + "10", "001", '含,"号']
    svc, k, ref = open_case(tmp_path, keys, survey)
    action = "导出检查点成果包" if survey else "打包缓冲区结果"
    command = "survey.archive" if survey else "gis.buffer_archive"
    entry = run(svc, k, action)["entries"][-1]
    replay = execute(command, {}, [], workspace=ref)
    assert replay.notices == entry["notices"] and "单引号" in "".join(replay.notices)
    with ZipFile(io.BytesIO(base64.b64decode(replay.result["archive"]))) as z:
        for name in ["residuals.csv", "check_distribution.csv"] if survey else ["parcels.csv"]:
            rows = list(csv.reader(io.StringIO(z.read(name).decode("utf-8-sig"))))[1:]
            assert [r[0] for r in rows] == ["'" + key for key in keys[:3]] + keys[3:]
            assert [r[0].removeprefix("'") for r in rows] == keys
    reopened = Service(Project(tmp_path / "编号.smartapp"))
    assert run(reopened, k, "核对本次对话")["entries"][-1]["audit"]["archiveReferences"] == 1
    assert execute(command, {}, [], workspace=ref).result == replay.result


@pytest.mark.parametrize("replacement", [b"wrong", b"100"])
def test_K18_03_wrong_id_after_preview_blocks_archive(tmp_path, monkeypatch, replacement):
    svc, k, ref = open_case(tmp_path, [str(i) for i in range(1, 102)], False)
    writer = result_archive.csv_bytes

    def damaged(header, rows):
        data = writer(header, rows)
        assert b"\r\n101," in data
        return data.replace(b"\r\n101,", b"\r\n" + replacement + b",")

    monkeypatch.setattr(result_archive, "csv_bytes", damaged)
    result = execute("gis.buffer_archive", {}, [], workspace=ref)
    assert result.error == "integrity" and not result.result
    assert not run(svc, k, "打包缓冲区结果")["entries"][-1].get("bufferBundle")


def test_K18_03_zonal_id_notice_matches_both_files():
    from test_zonal import PARAMS, pair, parcels

    zones = parcels([(0, -20, 15, 0), (15, -20, 40, 0)])
    obj = json.loads(zones.content)
    for item, key in zip(obj["features"], ["=8", "'=8"], strict=True):
        item["id"] = key
    zones.content = json.dumps(obj)
    reply = execute("rs.zonal", PARAMS, [zones, *pair()])
    assert not reply.error and "单引号" in "".join(reply.notices)
    with ZipFile(io.BytesIO(base64.b64decode(reply.result["archive"]))) as z:
        for name, column in [("zonal.csv", 0), ("zonal_balance.csv", 1)]:
            rows = list(csv.reader(io.StringIO(z.read(name).decode("utf-8-sig"))))[1:]
            assert sorted(r[column] for r in rows if r[column]) == ["''=8", "'=8"]
