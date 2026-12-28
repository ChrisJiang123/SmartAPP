"""Export rehearsed conversations only on explicit request and successful validation."""

import json
import sys

import pytest
import replay_flows
from sa_agent.work import Service
from sa_tools.project import Project


def cases(path):
    rows = [
        {"id": "a", "ask": "不要计算 NDVI", "expect": {"behavior": "block"}},
        {
            "id": "b",
            "ask": "计算NDVI，红光第1层，近红外第2层",
            "expect": {
                "goal": "raster_ndvi",
                "behavior": "plan",
                "values": {"red_band": 1, "nir_band": 2},
            },
        },
    ]
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf8")


def test_K01_08_replay_saved_project(tmp_path, monkeypatch, capsys):
    file = tmp_path / "输入.jsonl"
    cases(file)
    before = file.read_bytes()
    dest = tmp_path / "回归.smartapp"
    args = ["replay-flows", str(file)]
    monkeypatch.setattr(sys, "argv", args)
    assert replay_flows.main() == 0
    assert list(tmp_path.iterdir()) == [file]
    capsys.readouterr()
    monkeypatch.setattr(sys, "argv", [*args, "--project", str(dest)])
    assert replay_flows.main() == 0
    summary = json.loads(capsys.readouterr().out)
    assert summary["reopened"] == 2 and summary["counts"] == {"completed": 1, "blocked": 1}
    assert file.read_bytes() == before and "NDVI" not in str(summary)
    app = Service(Project(dest))
    assert len(app.db.chats()) == 2
    db = app.db.path.read_bytes()
    assert replay_flows.main() == 2 and app.db.path.read_bytes() == db


@pytest.mark.parametrize("fail", ["audit", "calculation", "suffix"])
def test_K01_08_no_partial_replay(tmp_path, monkeypatch, fail):
    file = tmp_path / "外部.jsonl"
    cases(file)
    dest = tmp_path / ("回归" if fail == "suffix" else "回归.smartapp")
    monkeypatch.setattr(sys, "argv", ["replay-flows", str(file), "--project", str(dest)])
    if fail == "audit":
        monkeypatch.setattr(replay_flows, "check_project", lambda *args: False)
    if fail == "calculation":
        monkeypatch.setattr(replay_flows, "one", lambda *args: "bad-block")
    assert replay_flows.main() != 0
    assert list(tmp_path.iterdir()) == [file]
