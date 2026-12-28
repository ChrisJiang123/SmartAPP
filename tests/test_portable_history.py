"""Walk every revision of a moved project, including mixed formats, archived outputs and forks."""

import base64
import hashlib
import shutil
import zipfile
from io import BytesIO

from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_projection import points
from test_survey import sample
from test_uncovered import dataset


def test_K01_01_K01_04_K01_05_K03_04_portable_undo_redo_every_operation(tmp_path):
    src = tmp_path / "原始项目.smartapp"
    app = Service(Project(src))
    k = app.db.create()
    versions = [None]
    batches = [
        ("半径10米缓冲区", dataset()),
        ("面积改成公顷", []),
        ("导出未覆盖面", []),
        ("求NDVI", [scene()]),
        ("标题改成林区", []),
        ("转成2000三度带114度", points()),
        ("加带号", []),
        ("比较两期影像，第1波段，阈值5", pair()),
        ("求四参数，EPSG:4547，椭球高", [sample(check_shift=0.03)]),
        ("把标题改成检查点残差", []),
    ]
    for n, (words, files) in enumerate(batches, 1):
        current = run(app, k, words, files)["current"]
        assert current and (current["version"], current["parent"]) == (n, n - 1)
        versions.append(current)
    bundles = [
        ("gis.buffer_archive", 3, "导出第3版地块覆盖包", "bufferBundle"),
        ("rs.ndvi_archive", 5, "导出第5版植被指数成果包", "ndviBundle"),
        ("survey.archive", 10, "下载第10版的测绘检查包", "surveyBundle"),
    ]
    refs = {}
    for cmd, n, words, label in bundles:
        state = run(app, k, words)
        assert state["current"] == versions[-1]
        refs[n] = state["entries"][-1][label]["sha256"]
    original = app.state(k)
    moved = shutil.copytree(src, tmp_path / "图件和历史 乙.smartapp")
    for i in range(len(batches), 0, -1):
        copy = Service(Project(moved))
        assert copy.state(k)["current"] == versions[i]
        assert run(copy, k, "撤销")["current"] == versions[i - 1]
        assert run(copy, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == len(batches)
    for i in range(1, len(versions)):
        copy = Service(Project(moved))
        assert run(copy, k, "恢复上一操作")["current"] == versions[i]
        assert copy.db.lineage(k, i) == app.db.lineage(k, i)
    assert run(copy, k, "撤销")["current"] == versions[-2]
    branch = run(copy, k, "把标题改成复核")["current"]
    assert branch["version"] == 11 and branch["parent"] == 9
    assert run(copy, k, "重做")["current"] == branch
    for cmd, n, words, label in bundles:
        ref = ProjectRef(copy.db.path, k)
        output = execute(cmd, {"version": n}, [], workspace=ref)
        packed = base64.b64decode(output.result["archive"], validate=True)
        assert hashlib.sha256(packed).hexdigest() == refs[n]
        with zipfile.ZipFile(BytesIO(packed)) as z:
            assert z.testzip() is None
    assert app.state(k) == original


def test_K03_04_K07_03_title_does_not_dispatch_its_contents(tmp_path):
    svc = Service(Project(tmp_path / "名称.smartapp"))
    k = svc.db.create()
    first = run(svc, k, "半径10米缓冲区", dataset())["current"]
    for n, title in enumerate(
        ("检查点残差", "NDVI 植被指数", "示例区", "比较两期影像", "删除图层", "测区 EPSG:4547"), 2
    ):
        state = run(svc, k, "把标题改成" + title)
        renamed = state["current"]
        assert renamed["query"] == first["query"] | {"title": title}
        assert renamed["dataset"] == first["dataset"] and renamed["rows"] == first["rows"]
        assert renamed["version"] == n and renamed["parent"] == 1
        assert run(svc, k, "撤销")["current"] == first
    extra = run(svc, k, "把标题改成检查点残差", [scene()])
    assert extra["current"] == first and not extra["pending"]
