"""Keep measurements from older projects readable, including rounded inputs."""

import pytest
from sa_agent.gis_origins import gis_origins
from sa_agent.work import Service
from sa_spec.distance import normalize
from sa_spec.phrases import fragments
from sa_spec.provenance import resolved_params
from sa_tools.project import ChatPosition, Project
from sa_tools.registry import execute
from test_gis import Q, files
from test_lineage import run
from test_project_audit import check
from test_radius_precision import ROUNDED
from test_recorded_threshold import earlier as old_image
from test_uncovered import dataset


def earlier_distance(path, value=ROUNDED + "米", *, buffer=False, mixed=False):
    if mixed:
        app, key = old_image(path)
    else:
        app = Service(Project(path))
        key = app.db.create()
    prior = app.db.read(key)
    data = dataset() if buffer else files()
    command = "gis.buffer" if buffer else "gis.near"
    raw = "半径" + value + "缓冲区" if buffer else "找出水源周边" + value + "内的地块"
    metres = normalize(fragments(value)[0]).removesuffix("米")
    params = Q | {"radius": float(metres)}
    result = execute(command, params, data)
    assert not result.error
    entry = {"user": raw, "answer": "早期统计"}
    origins = gis_origins(resolved_params(result.result), [raw], {}, [*prior["entries"], entry])
    app.db.save(
        key,
        entry,
        expected=ChatPosition.from_state(prior),
        files=data,
        output=result.result
        | {"origins": origins, "notices": result.notices, "losses": result.losses, "demo": False},
        command=command,
    )
    return app, key


@pytest.mark.parametrize("buffer", [False, True])
@pytest.mark.parametrize(
    "value", [ROUNDED + "米", "500.00000000000001米", "４９９．９９９９９９９９９９９９９９米"]
)
def test_K01_05_K18_03_reopen_radius_source_words(tmp_path, value, buffer):
    path = tmp_path / "距离.smartapp"
    previous, key = earlier_distance(path, value, buffer=buffer)
    saved = previous.db.read(key)["current"]
    assert saved["origins"]["radius"]["quote"] == value
    app = Service(Project(path))
    audit = check(app, key)
    assert not audit.error and audit.result["radiusReview"] == [1]
    assert "rasterReview" not in audit.result
    state = run(app, key, "核对本次对话")
    assert state["current"] == saved
    entry = state["entries"][-1]
    assert "距离" in entry["answer"] and "影像" not in entry["answer"]
    (problem,) = entry["problems"]
    assert "第 1 版" in problem and "距离" in problem and "原话" in problem
    assert Service(Project(path)).db.read(key)["current"] == saved


@pytest.mark.parametrize("buffer", [False, True])
@pytest.mark.parametrize(
    "value", ["半公里", "500.0000米", "0.4999999999999999公里", "五百米", "499.9999米"]
)
def test_K01_05_K18_03_normalized_metres_and_equal_quotes(tmp_path, value, buffer):
    app, key = earlier_distance(tmp_path / "相同.smartapp", value, buffer=buffer)
    audit = check(app, key)
    assert not audit.error and "radiusReview" not in audit.result
    assert "problems" not in run(app, key, "核对本次对话")["entries"][-1]


def test_K01_05_K18_03_mixed_history_includes_each_problem_once(tmp_path):
    path = tmp_path / "影像和周边.smartapp"
    app, key = earlier_distance(path, mixed=True)
    image = run(app, key, "撤销")["current"]
    assert image["analysis"] == "change"
    state = run(app, key, "核对本次对话")
    assert state["current"] == image
    entry = state["entries"][-1]
    assert "影像" in entry["answer"] and "距离" in entry["answer"]
    assert entry["answer"].count("。") <= 3
    assert entry["audit"]["radiusReview"] == [2]
    assert entry["audit"]["rasterReview"] == [
        {"version": 1, "source": "pair", "reason": "input_threshold"}
    ]
    first, second = entry["problems"]
    assert "阈值" in first and "第 1 版" in first
    assert "距离" in second and "第 2 版" in second
    assert run(app, key, "重做")["current"]["analysis"] == "near"
