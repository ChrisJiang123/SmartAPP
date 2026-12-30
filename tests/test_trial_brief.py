"""A review must give actionable limits and a scoped test result with the five cases."""

from test_installed_review import prepare
from test_review_comparison import scenario

from tools.checkpoint import baseline, installed_page


def test_K18_02_K18_03_pending_choices_in_order(tmp_path):
    folder, proof, previous = scenario(tmp_path)
    proof["baseline"] = baseline(previous, proof)
    proof["benchmark"]["timing"] = {"goal": "survey", "slowestMs": 113}
    html = installed_page(folder, proof)
    assert html.count("<li>") == 3
    assert html.index("内部重叠") < html.index("地块编号") < html.index("重复指定面积单位")
    assert "最慢一组为测量，用时 113 毫秒" in html and "上次" not in html
    assert "本组测试未发现静默出错" in html and "尚未通过正式交付验收" in html
    assert "常驻侧栏" in html and "半径" in html and "连续修改" in html
    assert "@media print" in html and "size:A4" in html
    assert "运行上方安装包" in html and proof["installer"] in html
    assert "http:" not in html and "https:" not in html and "<script" not in html


def test_K18_03_unscored_trial_does_not_claim_correctness(tmp_path):
    folder, proof, _ = prepare(tmp_path)
    html = installed_page(folder, proof)
    assert "未运行安装版对话评测" in html
    assert "未发现静默出错" not in html and "最慢一组" not in html
