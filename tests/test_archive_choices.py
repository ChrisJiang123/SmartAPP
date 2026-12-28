"""Selections on the CLI must identify one member across the whole invocation."""

import base64
import hashlib
import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_archive import zipped
from test_cli import invoke
from test_gis import Q
from test_gpkg_parcels import multiple
from test_lineage import run
from test_site_columns import SELECTION, sites


def grouped():
    return zipped({"原件/" + f.name: base64.b64decode(f.content) for f in (sites(), multiple())})


def options(path):
    return [
        "gis.buffer",
        "--input",
        str(path),
        "--params",
        json.dumps(Q),
        "--gpkg-layer",
        "田块",
        "--gpkg-id",
        "宗地号",
        "--site-columns",
        *SELECTION.values(),
    ]


def test_K03_06_K01_05_cli_grouped_choices_dry_run_and_reproduction(tmp_path):
    f = grouped()
    path = tmp_path / f.name
    args = options(path)
    status, reply = invoke(*args, "--dry-run")
    assert status == 0 and reply["inputs"] is None and not path.exists()
    raw = base64.b64decode(f.content)
    path.write_bytes(raw)
    status, answer = invoke(*args)
    assert status == 0
    record = answer["results"][0]
    assert [r["id"] for r in record["result"]["rows"]] == ["地-001", "地-002"]
    assert record["result"]["covered"] == pytest.approx(20000)
    assert sum(f.name in text for text in record["notices"]) == 1
    assert path.read_bytes() == raw and not (tmp_path / "原件").exists()

    app = Service(Project(tmp_path / "组合.smartapp"))
    k = app.db.create()
    run(app, k, "学校周围500米缓冲", [f])
    for choice in (*SELECTION.values(), "田块", "宗地号"):
        state = run(app, k, choice)
    assert state["current"]["rows"] == record["result"]["rows"]
    sources = app.db.lineage(k, 1)[-1]["sources"]
    assert all(s["archive"]["sha256"] == hashlib.sha256(raw).hexdigest() for s in sources)
    assert {s["archive"]["member"] for s in sources} == {"原件/" + s["name"] for s in sources}


@pytest.mark.parametrize("suffix", [".gpkg", ".csv"])
def test_K01_03_zip_choice_does_not_apply_to_two_files(tmp_path, suffix):
    p = tmp_path / "中文.zip"
    archive = grouped()
    p.write_bytes(base64.b64decode(archive.content))
    second = tmp_path / ("其他" + suffix)
    second.write_bytes(base64.b64decode((sites() if suffix == ".csv" else multiple()).content))
    status, result = invoke(*options(p), "--input", str(second))
    assert status != 0 and result["error"] == "params"


def test_K01_03_zip_cannot_ignore_absent_targets(tmp_path):
    src = tmp_path / "单表.zip"
    src.write_bytes(base64.b64decode(zipped({"表.csv": b"id,E,N"}).content))
    status, result = invoke(*options(src))
    assert status != 0 and result["error"] == "params"
