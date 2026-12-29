"""Keep a plain-language comparison pending until both numbers are explicit."""

import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import ChangeQuery, Issue
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_service import ready
from test_zonal import parcels

WHOLE = "比较两期影像"
ZONE = "，按地块统计变化面积"
SOURCE = "，地块源 EPSG:4547"


@pytest.mark.parametrize(
    "start", ["看看这两张图哪里变了", "帮我找出前后两张影像哪里变了", "两期影像变化检测", WHOLE]
)
@pytest.mark.parametrize(
    "first,last",
    [("第１层", "阈值５"), ("阈值５", "第１层"), ("第１层，阈值５", ""), ("阈值５，第１层", "")],
)
def test_K07_03_K18_02_ask_in_either_order(tmp_path, start, first, last):
    path = tmp_path / "两期.smartapp"
    app = Service(Project(path))
    k = app.db.create()
    initial = run(app, k, start, pair())
    row = initial["entries"][-1]
    assert initial["pending"] and not initial["current"]
    assert "波段" in row["answer"] and "阈值" in row["answer"] and "？" in row["answer"]
    assert not row.get("options") and not row.get("pendingOrigins")
    wrong = run(app, k, "第1层，阈值5米")
    assert wrong["pending"] == initial["pending"] and not wrong["current"]
    app = Service(Project(path))
    state = run(app, k, first)
    if last:
        assert state["pending"] and not state["current"]
        assert ("阈值" if last.startswith("阈值") else "波段") in state["entries"][-1]["answer"]
        state = run(Service(Project(path)), k, last)
    out = state["current"]
    assert out["count"] == 2 and out["version"] == 1 and not state["pending"]
    assert out["query"] == ChangeQuery(band=1, threshold=5).model_dump()
    for field, quote in [("band", "第１层"), ("threshold", "阈值５")]:
        origin = out["origins"][field]
        assert origin["turn"] == (3 if quote in first else 4) and origin["quote"] == quote


@pytest.mark.parametrize("source", ["", SOURCE])
@pytest.mark.parametrize("instant", [True, False])
def test_K07_03_K18_03_keep_scope_and_source(tmp_path, source, instant):
    app = Service(Project(tmp_path / "分区.smartapp"))
    k = app.db.create()
    data = [*pair(), parcels([(0, -20, 10, 0)])]
    words = [WHOLE + ZONE + source, "阈值5", "第1层"]
    if not source:
        words.append("地块源 EPSG:4547")
    if instant:
        with app.lock:
            for i, text in enumerate(words):
                app.submit(k, text, data if i == 0 else [])
        state = ready(app, k)
    else:
        for i, text in enumerate(words):
            state = run(app, k, text, data if i == 0 else [])
            if i < len(words) - 1:
                assert state["pending"] and not state["current"]
    out = state["current"]
    assert out and out["zonal"]["inside"]["area"] == 100
    assert out["origins"]["source"]["turn"] == (1 if instant or source else 4)
    assert out["origins"]["band"]["turn"] == (1 if instant else 3)
    assert out["origins"]["threshold"]["turn"] == (1 if instant else 2)


@pytest.mark.parametrize(
    "extra",
    [
        "，只算增加的像元",
        "，阈值未知",
        "，按社区计算",
        "，第0层",
        "，地块源EPSG:4547",
        "，",
        ZONE + "，地块源 EPSG:4326",
    ],
)
def test_K07_03_never_discard_a_bad_clause(extra):
    with pytest.raises(Issue):
        parse(WHOLE + extra, None, True)


def test_K07_03_K18_03_missing_file_single_band_and_previous_version(tmp_path):
    app = Service(Project(tmp_path / "单层.smartapp"))
    k = app.db.create()
    missing = run(app, k, WHOLE, pair()[:1])
    assert not missing["entries"][-1].get("pairPending")
    current = run(app, k, WHOLE + "，第1层，阈值5", pair())["current"]
    assert current["version"] == 1
    assert run(app, k, "比较两期单波段影像", pair())["pending"]
    bad = run(app, k, "阈值6，第2层")
    assert bad["pending"] and bad["current"] == current and "层" in bad["entries"][-1]["answer"]
    waiting = run(app, k, "第1层")
    assert waiting["pending"] and waiting["current"] == current
    assert run(app, k, "阈值6")["current"]["count"] == 0
