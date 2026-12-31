"""Show only the count of verified pictures, keeping the five dialogue receipts narrow."""

import json

import pytest
from test_installed_review import prepare

from tools.checkpoint import installed_page, preserve_review


def test_K11_03_K11_08_indicate_both_checked_and_attached_captures(tmp_path):
    folder, proof, _ = prepare(tmp_path)
    proof["checks"].append({"verifiedCaptures": 31, "unrelated": "private"})
    (folder / "extra.png").write_bytes(b"private")
    page = preserve_review(folder, proof)
    receipt = json.loads(page.with_name("desktop.json").read_text("utf8"))
    assert [v["verifiedCaptures"] for v in receipt["checks"] if "verifiedCaptures" in v] == [31]
    assert len(list(page.parent.glob("*.png"))) == len(receipt["screenshots"]) == 12
    assert "private" not in str(receipt)
    html = page.read_text("utf8")
    assert "逐一核对了 31 张桌面截图，本页附 12 张" in html
    assert "private" not in html and "extra.png" not in html
    assert installed_page(page.parent, receipt) == html


def test_K11_03_prior_reviews_do_not_claim_a_count_they_never_recorded(tmp_path):
    folder, proof, _ = prepare(tmp_path)
    old = preserve_review(folder, proof)
    assert "逐一核对了" not in old.read_text("utf8")
    assert "verifiedCaptures" not in old.with_name("desktop.json").read_text("utf8")


@pytest.mark.parametrize("values", [[False], [None], ["50"], [100.0], [11], [-1], [34, 34], [55, 56]])
def test_K11_03_disallow_ambiguous_desktop_counts_before_copy(tmp_path, values):
    folder, proof, _ = prepare(tmp_path)
    proof["checks"].extend({"verifiedCaptures": n} for n in values)
    before = set(tmp_path.iterdir())
    with pytest.raises(ValueError, match="截图"):
        preserve_review(folder, proof)
    assert set(tmp_path.iterdir()) == before
