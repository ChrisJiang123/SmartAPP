"""Separate a passing installed trial from human acceptance of migration decisions."""

from test_installed_review import prepare

from tools.checkpoint import CASES, installed_page


def test_K18_03_report_keeps_pacific_exception_visible_without_an_extra_decision(tmp_path):
    folder, proof, _ = prepare(tmp_path)
    content = installed_page(folder, proof)
    assert "待试用" in content and "T02" in content
    assert "EPSG:3832" in content and "东坐标" in content and "折回" in content
    assert "日界线" in content and "未签名" in content
    assert content.count("<li>") == 3 and content.count("<article>") == 5
    for phrase, _, links in CASES.values():
        assert content.count(phrase) == 1
        for capture in links:
            assert f'href="{capture}.png"' in content
    assert "迁移已通过" not in content and "所有数据" not in content
