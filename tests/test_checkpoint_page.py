"""The local desktop review page must describe the tested package and only its own screenshots."""

from pathlib import Path

import pytest

from tools.checkpoint import page


def data():
    return {
        "passed": True,
        "errors": [],
        "installer": "SmartApp-0.0.98-win-x64.exe",
        "sha256": "9" * 64,
        "checks": [{"conversationControls": 6, "windowControls": 15, "originalWindowLimitMet": False}],
        "t02": {
            "vegetation": ["ndvi", "band-stats", "missing-nir", "ndvi-origins"],
            "coordinates": ["projection"],
            "encoding": ["encoding", "shape-source"],
            "inspection": ["inspect", "inspect-choice", "inspect-again"],
            "buffer": ["question", "buffer"],
        },
    }


def test_K18_02_K01_03_review_contains_every_case_and_all_screens(tmp_path):
    proof = data()
    for cases in proof["t02"].values():
        for tag in cases:
            (tmp_path / (tag + ".png")).write_bytes(b"png")
    text = page(tmp_path, proof)
    assert text.count("<article>") == 5
    assert "算一下这张影像的植被指数，出张图" in text and "这批坐标转成 2000 三度带 114 度" in text
    assert proof["sha256"] in text and "../" + proof["installer"] in text
    assert "http:" not in text and "https:" not in text and "<script" not in text
    assert "15" in text and "试用" in text
    assert all(f'href="{tag}.png"' in text for tags in proof["t02"].values() for tag in tags)
    (tmp_path / "ndvi-origins.png").unlink()
    with pytest.raises(ValueError):
        page(tmp_path, proof)


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("passed", False),
        ("errors", ["broken"]),
        ("installer", "../outside.exe"),
        ("sha256", "bad"),
        ("checks", []),
        ("t02", {}),
    ],
)
def test_K18_02_reject_broken_desktop_proof(tmp_path, name, value):
    proof = data()
    for cases in proof["t02"].values():
        for tag in cases:
            Path(tmp_path, tag + ".png").write_bytes(b"png")
    proof[name] = value
    with pytest.raises(ValueError):
        page(tmp_path, proof)
