"""A historical peak must come from its own checked version, not the live map."""

import base64
import json
import shutil

from sa_agent.work import Service
from sa_tools.project import Project
from test_cli import invoke
from test_csv_points import table
from test_lineage import run
from test_peak_lookup import FIT, SQUARE, checked, lookup
from test_survey_distribution import synthetic


def test_K07_06_K02_04_controls_never_win_a_check_comparison(tmp_path):
    # The +20 and -20 reference height shifts on opposite controls cancel
    # exactly in the fitted mean. The largest check therefore has magnitude 3.
    data = synthetic(controls=SQUARE, offsets={1: (0, 0, 3)})
    rows = base64.b64decode(data.content).decode("utf-8-sig").splitlines()
    for index, height in ((1, 31), (3, -9)):
        fields = rows[index].split(",")
        assert fields[1] == "control"
        fields[-1] = str(height)
        rows[index] = ",".join(fields)
    service = Service(Project(tmp_path / "分组.smartapp"))
    key = service.db.create()
    first = run(service, key, FIT, [table("\n".join(rows) + "\n")])["current"]
    assert abs(first["rows"][0]["deltaH"]) == 20
    report = lookup(service, key, peak="height").result
    assert report["point"]["id"] == "check1"
    assert report["peak"]["value"] == -3


def test_K01_04_K07_06_K11_04_compare_after_copy_without_switching_source(tmp_path):
    origin = tmp_path / "原始.smartapp"
    service, key, first = checked(origin)
    next_table = synthetic(controls=SQUARE, offsets={0: (6, 8, 0)})
    second = run(service, key, FIT, [next_table])["current"]
    assert second["version"] == 2
    folder = shutil.copytree(origin, tmp_path / "副本.smartapp")
    app = Service(Project(folder))
    old = run(app, key, "第1版哪个检查点的平面残差最大")
    assert old["current"] == second
    old_peak = old["entries"][-1]["pointLookup"]
    assert old_peak["point"]["id"] == "check1" and old_peak["peak"]["magnitude"] == 5
    live = run(app, key, "请定位平面残差最大的检查点")
    assert live["current"] == second
    current = live["entries"][-1]["pointLookup"]
    assert current["point"]["id"] == "check0" and current["peak"]["magnitude"] == 10
    assert run(app, key, "撤销")["current"] == first
    assert run(app, key, "哪个检查点平面残差最大")["entries"][-1]["pointLookup"] == old_peak
    assert run(app, key, "重做")["current"] == second
    for n, expected in enumerate((old_peak, current), 1):
        code, reply = invoke(
            "project.points",
            "--params",
            json.dumps({"peak": "horizontal", "version": n}),
            "--project",
            str(folder),
            "--chat",
            key,
        )
        assert code == 0 and reply["results"][0]["result"] == expected
    assert service.db.read(key)["current"] == second
    assert len(service.db.read(key)["entries"]) == 2
