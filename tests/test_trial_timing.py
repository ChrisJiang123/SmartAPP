"""Time complete local conversations without writing prompts to the review."""

import json

import httpx
import installed_benchmark as bench
import pytest
from test_review_comparison import scenario

from tools.checkpoint import baseline, installed_page, preserve_review


@pytest.mark.parametrize(
    "goal,title",
    [
        ("vector", "缓冲区"),
        ("survey", "测量"),
        ("raster", "两期变化"),
        ("raster_ndvi", "植被指数"),
        ("raster_zonal", "分区统计"),
        (None, "按预期拦截"),
    ],
)
def test_K07_03_K18_03_longest_end_to_end_time(monkeypatch, tmp_path, goal, title):
    ticks = iter([111, 30_000_111, 40_000_000, 98_345_678, 99_000_000, 101_000_001])
    monkeypatch.setattr(bench.time, "perf_counter_ns", lambda: next(ticks))
    monkeypatch.setattr(bench, "one", lambda *args: "blocked" if goal is None else "completed")
    cases = [
        {"expect": {"behavior": "block"}},
        {"ask": "private", "expect": {"goal": goal, "behavior": "ask" if goal else "block"}},
        {"expect": {"behavior": "block"}},
    ]
    with httpx.Client() as client:
        report = bench.measure(client, cases)
    record = report["timing"]
    assert record == {"slowestMs": 58, "goal": goal or "block"}
    folder, proof, previous = scenario(tmp_path)
    proof["benchmark"]["timing"] = record
    proof["baseline"] = baseline(previous, proof)
    page = preserve_review(folder, proof)
    content = page.read_text("utf8")
    assert f"最慢一组为{title}，用时 58 毫秒" in content
    assert "本机" in content and "相同" in content and "private" not in content
    saved = json.loads(page.with_name("desktop.json").read_text("utf8"))
    assert saved["benchmark"]["timing"] == record
    assert content == installed_page(page.parent, saved)


@pytest.mark.parametrize(
    "timing",
    [
        {"goal": "<script>", "slowestMs": 55},
        {"goal": "vector", "slowestMs": True},
        {"goal": "vector", "slowestMs": -1},
        {"goal": "survey", "slowestMs": "105"},
        {"goal": ["survey"], "slowestMs": 105},
        {"goal": "survey", "slowestMs": 105, "ask": "private"},
        None,
        {},
    ],
)
def test_K18_03_timing_is_a_closed_record(tmp_path, timing):
    folder, proof, _ = scenario(tmp_path)
    proof["benchmark"]["timing"] = timing
    with pytest.raises(ValueError):
        installed_page(folder, proof)
