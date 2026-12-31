"""Older chat entries may quote a threshold that changed when stored as a float."""

import unicodedata
from decimal import Decimal

import pytest
from sa_agent.work import Service
from sa_tools.project import ChatPosition, Project
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run
from test_project_audit import check
from test_zonal import parcels

LONG = "5.0000000000000001"


def earlier(path, value=LONG, *, zonal=False):
    app = Service(Project(path))
    key = app.db.create()
    number = float(Decimal(unicodedata.normalize("NFKC", value)))
    data = pair()
    action = "rs.zonal" if zonal else "rs.change"
    text = "比较两期影像，第1波段，阈值" + value
    params = {"band": 1, "threshold": number}
    quotes = {"band": "第1波段", "threshold": "阈值" + value}
    if zonal:
        text += "，按地块统计变化面积，地块源 EPSG:4547"
        params["source"] = 4547
        quotes["source"] = "EPSG:4547"
        data.append(parcels([(0, -20, 40, 0)]))
    reply = execute(action, params, data)
    assert not reply.error
    origins = {
        name: {"source": "user", "turn": 1, "value": params[name], "quote": quote}
        for name, quote in quotes.items()
    }
    origins["title"] = {
        "source": "default",
        "value": reply.result["query"]["title"],
        "reason": "使用命令的默认标题。",
    }
    app.db.save(
        key,
        {"user": text, "answer": "先前结果"},
        expected=ChatPosition(0, 0, None),
        files=data,
        output=reply.result
        | {"origins": origins, "notices": reply.notices, "losses": reply.losses, "demo": False},
        command=action,
    )
    return app, key


@pytest.mark.parametrize("zonal", [True, False])
@pytest.mark.parametrize("value", [LONG, "4.9999999999999999", "４．０００００００００００００００１"])
def test_K01_05_K18_03_review_threshold_from_the_saved_words(tmp_path, zonal, value):
    path = tmp_path / "原话.smartapp"
    app, key = earlier(path, value, zonal=zonal)
    state = app.db.read(key)
    bundle = app.db.raster(key, 1, archive=True)
    reply = check(app, key)
    assert not reply.error
    assert reply.result["rasterReview"] == [
        {"version": 1, "source": "pair", "reason": "input_threshold"}
    ]
    assert app.db.read(key) == state
    reopened = Service(Project(path))
    answer = run(reopened, key, "核对本次对话")
    (message,) = answer["entries"][-1]["problems"]
    assert all(s in message for s in ["第 1 版", "阈值", "原话"])
    assert answer["current"] == state["current"]
    assert reopened.db.raster(key, 1, archive=True) == bundle


@pytest.mark.parametrize("value", ["5.0000", "５．００００", "5.000000000000001", "4.999999999999999"])
def test_K01_05_K18_03_exact_threshold_stays_clear(tmp_path, value):
    app, key = earlier(tmp_path / "对照.smartapp", value)
    reply = check(app, key)
    assert not reply.error and "rasterReview" not in reply.result
