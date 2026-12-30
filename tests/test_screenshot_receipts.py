"""Screenshots from a previous run are insufficient proof of an installed run."""

import hashlib
from pathlib import Path

import pytest
from test_checkpoint_page import data

from tools.checkpoint import installed_page, page


def sample(folder):
    info = data()
    info["screenshots"] = {}
    info["checks"].append({"closedWindows": 5})
    for group in info["t02"].values():
        for tag in group:
            raw = b"\x89PNG\r\n\x1a\n" + tag.encode()
            Path(folder, tag + ".png").write_bytes(raw)
            info["screenshots"][tag] = hashlib.sha256(raw).hexdigest()
    return info


def test_K18_02_only_proof_of_all_five_closed_desktops_can_publish(tmp_path):
    info = sample(tmp_path)
    assert installed_page(tmp_path, info) == page(tmp_path, info)
    assert installed_page(tmp_path, info).count("<article>") == 5
    info["checks"][-1] = {"closedWindows": 4}
    with pytest.raises(ValueError):
        installed_page(tmp_path, info)


@pytest.mark.parametrize(
    "variant",
    [
        "missing",
        "stale",
        "replaced",
        "duplicate",
        "extra",
        "partial",
        "wrong-type",
        "fake",
        "other-report",
    ],
)
def test_K18_03_K01_08_missing_run_or_changed_screenshot_fails(tmp_path, variant):
    info = sample(tmp_path)
    receipts = info["screenshots"]
    if variant == "missing":
        del info["screenshots"]
    if variant == "stale":
        receipts.pop("ndvi")
    if variant == "replaced":
        (tmp_path / "ndvi.png").write_bytes((tmp_path / "projection.png").read_bytes())
    if variant == "duplicate":
        info["t02"]["vegetation"].append("ndvi")
    if variant == "extra":
        receipts["../other"] = "1" * 64
    if variant == "partial":
        receipts["ndvi"] = "abcd"
    if variant == "wrong-type":
        info["screenshots"] = list(receipts)
    if variant == "fake":
        raw = b"not an image"
        (tmp_path / "ndvi.png").write_bytes(raw)
        receipts["ndvi"] = hashlib.sha256(raw).hexdigest()
    if variant == "other-report":
        info["t02"]["other"] = ["ndvi"]
    with pytest.raises(ValueError):
        installed_page(tmp_path, info)
