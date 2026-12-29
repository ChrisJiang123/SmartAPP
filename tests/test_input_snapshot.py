"""Freeze job inputs across caller changes, progress callbacks and rapid corrections."""

import threading

import pytest
from sa_agent.work import Service
from sa_spec.models import ArchiveRef
from sa_tools.project import Project
from sa_tools.registry import execute
from test_change import Q as CHANGE
from test_change import pair
from test_gis import Q, files
from test_service import ready


@pytest.mark.parametrize(
    "command,params,make",
    [
        ("gis.buffer", Q, files),
        ("rs.change", CHANGE, pair),
        ("rs.check_pair", {"band": 1}, pair),
        ("data.summary", {}, pair),
    ],
)
def test_K18_03_K01_03_registry_uses_original_input_roles(command, params, make):
    sources = make()
    baseline = execute(command, params, sources)
    assert not baseline.error
    visited = []

    def step(index):
        visited.append(index)
        if len(visited) == 1:
            sources.reverse()
            sources[0].name = "新附件.tif"
            sources[1].content = "已换附件"
            sources.clear()

    outcome = execute(command, params, sources, step)
    assert visited and not sources
    assert outcome == baseline


def test_K18_03_K01_05_inflight_request_keeps_original_files_and_words(tmp_path, monkeypatch):
    app = Service(Project(tmp_path / "项目.smartapp"))
    key = app.db.create()
    text = "半径500米缓冲区"
    opened = threading.Event()
    release = threading.Event()
    original = app._run
    jobs = []

    def hold(k, job, state):
        jobs.append(job)
        opened.set()
        release.wait(10)
        original(k, job, state)

    monkeypatch.setattr(app, "_run", hold)
    inputs = files()
    app.submit(key, text, inputs)
    try:
        assert opened.wait(5)
        app.state(key)["busy"]["words"].append("改为800米")
        inputs[0].name = "后来改名.geojson"
        inputs[1].content = "{}"
        inputs.clear()
        assert app.state(key)["busy"]["words"] == [text]
        assert [f.name for f in jobs[0].files] == [f.name for f in files()]
    finally:
        release.set()
    state = ready(app, key)
    assert state["current"]["query"]["radius"] == 500
    assert state["entries"][-1]["user"] == text
    assert app.db.files(state["current"]["dataset"])[0] == files()


def test_K18_03_K01_05_replacement_gets_fresh_bindings_but_shares_immutable_bytes(tmp_path, monkeypatch):
    app = Service(Project(tmp_path / "接续.smartapp"))
    key = app.db.create()
    sent = pair()
    sent[0].archive = ArchiveRef(name="输入.zip", member="旧.tif", sha256="0" * 64)
    jobs = []
    monkeypatch.setattr(threading.Thread, "start", lambda _: None)
    app.submit(key, "核对两期影像第1波段", sent)
    jobs.append(app.jobs[key])
    app.submit(key, "比较变化，阈值5", [])
    jobs.append(app.jobs[key])
    assert jobs[0].stopped.is_set()
    previous, current = [job.files for job in jobs]
    assert previous is not sent and previous is not current
    for i in range(2):
        assert sent[i] is not previous[i] and previous[i] is not current[i]
        assert sent[i].content is previous[i].content is current[i].content
    sent[0].archive.member = "新.tif"
    previous[0].archive.member = "中间.tif"
    previous.clear()
    assert current[0].archive.member == "旧.tif" and len(current) == 2
