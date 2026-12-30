"""The versioned trial review must survive the next installed desktop check."""

import hashlib
import json
from pathlib import Path

import pytest
from test_screenshot_receipts import sample

from tools.checkpoint import installed_page, preserve_review


def prepare(tmp_path: Path):
    folder = tmp_path / "installed"
    folder.mkdir()
    proof = sample(folder)
    setup = tmp_path / proof["installer"]
    setup.write_bytes(b"first installer")
    proof["sha256"] = hashlib.sha256(setup.read_bytes()).hexdigest()
    return folder, proof, setup


def test_K18_02_K18_03_previous_dialogues_stay_with_the_tested_installer(tmp_path):
    folder, proof, setup = prepare(tmp_path)
    (folder / "other.png").write_bytes(b"unrelated")
    proof["other"] = "private"
    proof["checks"].append({"internal": "private"})
    path = preserve_review(folder, proof)
    assert path.name == "index.html" and path.parent.parent == tmp_path
    assert setup.stem in path.parent.name
    assert path.parent != folder
    receipt = json.loads((path.parent / "desktop.json").read_text("utf8"))
    assert "private" not in str(receipt)
    assert {p.name for p in path.parent.iterdir()} == {
        "desktop.json",
        "index.html",
        *(k + ".png" for k in proof["screenshots"]),
    }
    assert installed_page(path.parent, receipt) == path.read_text("utf8")
    assert setup.read_bytes() == b"first installer"
    second = preserve_review(folder, proof)
    assert second != path
    (folder / "ndvi.png").write_bytes(b"another run")
    assert installed_page(path.parent, receipt) == path.read_text("utf8")


@pytest.mark.parametrize(
    "variant",
    ["missing installer", "replaced installer", "path", "failed", "missing image", "changed image"],
)
def test_K01_08_K18_03_check_all_inputs_before_creating_the_review(tmp_path, variant):
    folder, proof, setup = prepare(tmp_path)
    if variant == "missing installer":
        setup.unlink()
    if variant == "replaced installer":
        setup.write_bytes(b"other bytes")
    if variant == "path":
        proof["installer"] = "../unrelated.exe"
    if variant == "failed":
        proof["passed"] = False
    if variant == "missing image":
        (folder / "buffer.png").unlink()
    if variant == "changed image":
        (folder / "buffer.png").write_bytes(b"replacement")
    before = set(tmp_path.iterdir())
    with pytest.raises(ValueError):
        preserve_review(folder, proof)
    assert set(tmp_path.iterdir()) == before
