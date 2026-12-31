"""Compare disk-backed CLI results with the saved conversation at a tangent."""

import base64
import hashlib
import json

from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_cli import invoke
from test_gis import Q, files
from test_lineage import run
from test_radius_precision import BELOW, ROUNDED, SEARCH
from test_uncovered import dataset


def test_K03_06_K07_20_K18_03_cli_and_saved_selection_across_boundary(tmp_path):
    paths = []
    for item in files():
        path = tmp_path / item.name
        path.write_text(item.content, encoding="utf8")
        paths.append(path)
    originals = [path.read_bytes() for path in paths]
    values = [499.9999, float(BELOW), 500, 500.0001]
    params = [Q | {"radius": value} for value in values]
    code, reply = invoke("gis.near", "--params", json.dumps(params), "--input", *map(str, paths))
    assert code == 0 and len(reply["results"]) == 4
    folder = tmp_path / "周边.smartapp"
    app = Service(Project(folder))
    key = app.db.create()
    versions = []
    for number, value, count, row in zip(
        range(1, 5), values, (0, 0, 1, 1), reply["results"], strict=True
    ):
        if number == 1:
            state = run(app, key, SEARCH.format(value), files())
        else:
            state = run(app, key, f"改为{value}米")
        actual = state["current"]
        assert actual["version"] == number and not row["error"]
        expected = row["result"]
        assert expected["query"]["radius"] == value == actual["query"]["radius"]
        assert expected["count"] == count and expected["mu"] == count * 15
        for field in ("count", "mu", "rows", "parcels"):
            assert actual[field] == expected[field]
        assert f"{value} 米以内" in state["entries"][-1]["answer"]
        versions.append(actual)
    reopened = Service(Project(folder))
    for version, record in enumerate(versions, 1):
        assert reopened.db.read(key, version)["current"] == record
    assert run(reopened, key, "撤销")["current"] == versions[2]
    assert run(reopened, key, "撤销")["current"] == versions[1]
    assert run(reopened, key, "重做")["current"] == versions[2]
    assert [path.read_bytes() for path in paths] == originals


def test_K07_20_K18_03_refused_change_leaves_the_prepared_download_intact(tmp_path):
    folder = tmp_path / "导出.smartapp"
    app = Service(Project(folder))
    key = app.db.create()
    run(app, key, "半径10米缓冲区，面积按亩显示", dataset())
    changed = run(app, key, "半径改为25.50001米并导出")
    bundle = changed["entries"][-1]["bufferBundle"]
    assert bundle["version"] == 2
    refused = run(app, key, "半径改为" + ROUNDED + "米并导出")
    assert refused["current"] == changed["current"]
    assert "精度" in refused["entries"][-1]["answer"] and "bufferBundle" not in refused["entries"][-1]
    reopened = Service(Project(folder))
    ref = ProjectRef(reopened.db.path, key)
    data = execute("gis.buffer_archive", {"version": 2}, [], workspace=ref)
    assert not data.error
    raw = base64.b64decode(data.result["archive"])
    assert hashlib.sha256(raw).hexdigest() == bundle["sha256"]
    assert reopened.db.read(key)["current"]["query"]["radius"] == 25.50001
