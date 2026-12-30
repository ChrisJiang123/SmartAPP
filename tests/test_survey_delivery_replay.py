"""Boundary checks around the developer-only, pinned survey delivery validator."""

import base64
import hashlib
from copy import deepcopy

import pytest
import replay_survey_delivery as delivery
from sa_tools.project import ProjectRef
from sa_tools.registry import execute
from test_survey import Q
from test_survey_bundle import session


def test_K18_03_delivery_source_mismatch_rejected(monkeypatch):
    names = {"smartgis/delivery.py", "core/sg_data/formats.py", "smartgis/formats.py"}
    assert set(delivery.HASHES) == names
    data = {p: p.encode() for p in names}
    monkeypatch.setattr(delivery, "HASHES", {k: hashlib.sha256(v).hexdigest() for k, v in data.items()})
    for key in names:
        with pytest.raises(ValueError, match="摘要"):
            delivery.prepare(lambda name, k=key: data[name] + (b"!" if name == k else b""))


def test_K18_03_unchanged_input_and_real_csv_bytes(tmp_path):
    app, key, state = session(tmp_path / "项目.smartapp")
    bundle = execute("survey.archive", {}, [], workspace=ProjectRef(app.db.path, key))
    raw = base64.b64decode(bundle.result["archive"], validate=True)
    reference = {"statistics": {"parameters": {"checks": 4}}}
    original = deepcopy(reference)
    seen = []

    def check(params, report, files, groups):
        assert params == Q and groups == {"check": []}
        assert report["statistics"]["parameters"]["input_columns"] == state["inputColumns"]
        assert set(files) == {"residuals.csv", "check_distribution.csv", "transform.json"}
        assert files["residuals.csv"].startswith(b"\xef\xbb\xbf")
        if b"'=5," not in files["residuals.csv"]:
            raise ValueError("inconsistent delivery")
        seen.append(files["check_distribution.csv"])

    delivery.check(check, reference, {"check": []}, raw)
    assert reference == original and len(seen) == 1
    assert b"'=5," in seen[0]
    with pytest.raises(AssertionError):
        delivery.check(lambda *args: None, reference, {"check": []}, raw)
