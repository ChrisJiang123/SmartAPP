import base64
import hashlib
import io
import json
from zipfile import ZIP_DEFLATED, ZipFile

import pytest
from sa_agent.work import Service
from sa_data import archive
from sa_server.api import Turn
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import describe, execute, sample_files
from test_change import pair
from test_cli import invoke
from test_lineage import run
from test_ndvi import scene
from test_zonal import PARAMS
from test_zonal_shp import shp


def zipped(parts, name="现场资料.zip"):
    data = io.BytesIO()
    with ZipFile(data, "w", ZIP_DEFLATED) as out:
        for key, raw in parts.items():
            out.writestr(key, raw)
    return File(name=name, content=base64.b64encode(data.getvalue()).decode())


def sample_zip():
    return zipped({"资料/" + f.name: f.content for f in sample_files()})


def test_K01_02_K01_05_zip_hashes_and_cli(tmp_path):
    item = sample_zip()
    raw = base64.b64decode(item.content)
    app = Service(Project(tmp_path / "中文.smartapp"))
    key = app.db.create()
    assert not describe("data.unpack")["modifies"]
    first = run(app, key, "离水源500米以内的地块有哪些", [item])
    assert first["current"]["count"] == 73
    assert item.name in first["entries"][-1]["archiveNote"]
    changed = run(app, key, "改成800米")["current"]
    assert changed["count"] > 73
    saved = app.db.lineage(key, 2)[-1]
    for ref, original in zip(saved["sources"], sample_files(), strict=True):
        assert ref["archive"]["name"] == item.name
        assert ref["archive"]["member"] == "资料/" + original.name
        assert ref["archive"]["sha256"] == hashlib.sha256(raw).hexdigest()
        assert ref["sha256"] == hashlib.sha256(original.content.encode()).hexdigest()
    path = tmp_path / item.name
    params = json.dumps(first["current"]["query"])
    args = ["gis.near", "--params", params, "--input", str(path)]
    code, out = invoke(*args, "--dry-run")
    assert not code and out["archives"] == 1 and out["inputs"] is None and not path.exists()
    path.write_bytes(raw)
    code, out = invoke(*args)
    assert not code and out["results"][0]["result"]["count"] == 73
    assert path.read_bytes() == raw and not (tmp_path / "资料").exists()


@pytest.mark.parametrize(
    "entry",
    [
        "../目录/点.csv",
        "无效/../点.csv",
        "/点.csv",
        "C:/点.csv",
        "文档.txt",
        "包.zip",
        "点.csv:信息",
    ],
)
def test_K01_03_zip_unsupported_is_atomic(entry):
    item = zipped({"点.csv": "id,e,n", entry: b"abc"})
    result = execute("data.unpack", {}, [item])
    assert result.error == "zip_member" and not result.result


def test_K01_03_archive_limits_order_and_corruption(monkeypatch):
    for files, error in [
        ([zipped({str(i) + ".csv": b"1" for i in range(11)})], "zip_limit"),
        ([zipped({"a/地块.dbf": b"a", "b/地块.shp": b"b"})], "zip_group"),
        ([zipped({"前期.tif": b"x", "后期.tif": b"y"})], "zip_order"),
        ([zipped({"A/点.csv": b"x", "B/点.CSV": b"y"})], "duplicate_file"),
        ([zipped({"点.csv": b""})], "zip_member"),
        ([File(name="损坏.zip", content="YQ==")], "zip_invalid"),
    ]:
        reply = execute("data.unpack", {}, files)
        assert reply.error == error and not reply.result
    monkeypatch.setattr(archive, "BUDGET", 1024)
    assert execute("data.unpack", {}, [zipped({"点.csv": b"1" * 1025})]).error == "zip_limit"


def test_K01_02_single_ndvi_and_shp_with_two_separate_scenes():
    one = scene()
    result = execute("rs.ndvi", {}, [zipped({one.name: base64.b64decode(one.content)})])
    assert result.result["stats"]["valid"] == 4
    areas = zipped({"地块/" + f.name: base64.b64decode(f.content) for f in shp()})
    reply = execute("rs.zonal", PARAMS, [*pair(), areas])
    assert reply.result["zonal"]["changed"] == 2
    batch = execute("data.unpack", {}, [areas])
    with pytest.raises(ValueError):
        Turn(text="检查数据", files=batch.result["files"])


def test_K07_03_zipped_encoding_answer_preserves_metadata(tmp_path):
    app = Service(Project(tmp_path / "材料.smartapp"))
    key = app.db.create()
    areas = zipped({f.name: base64.b64decode(f.content) for f in shp(False)})
    first = run(app, key, "比较两期影像，第1波段，阈值5，按地块统计变化面积", [*pair(), areas])
    choice = first["entries"][-1]["options"][0]
    assert run(app, key, choice)["current"]["zonal"]["changed"] == 2
    sources = app.db.lineage(key, 1)[0]["sources"]
    assert sources[2]["archive"]["member"] == "界线.SHP" and sources[2]["codec"] == "utf-8"
