import json
import os

import pytest
from sa_gateway.bridge import Bridge, payload
from sa_runtime.engine import ASSETS
from sa_runtime.planner import confirm_scope, executable


def provider(body, key):
    assert key == "sample-secret"
    assert "东侧" in body["messages"][1]["content"]
    return {
        "choices": [
            {
                "message": {
                    "tool_calls": [
                        {"function": {"name": "prepare_job", "arguments": json.dumps({"side": "east"})}}
                    ]
                }
            }
        ]
    }


def test_K08_02_config(tmp_path):
    p = tmp_path / "test.toml"
    p.write_text('[models]\nplanner = "test-model"')
    assert payload(p, "east")["model"] == "test-model"


@pytest.mark.parametrize(
    "item",
    [
        {"type": "input_image", "image_url": "secret"},
        {"attributes": ["secret"]},
        {"geometry": {"coordinates": [1, 2]}},
    ],
)
def test_K08_03_reject(tmp_path, item):
    audit = tmp_path / "out.jsonl"
    b = Bridge(ASSETS / "gateway.toml", audit, lambda: "sample-secret", lambda _: None, "east", provider)
    with pytest.raises(PermissionError):
        b.response({"input": [item], "tools": []})
    assert "secret" not in audit.read_text() and "blocked" in audit.read_text()
    assert not b.called


@pytest.mark.skipif(os.name != "nt" or not executable().exists(), reason="Windows x64 engine required")
def test_K17_02_K08_03_engine_with_mock_provider(tmp_path):
    confirm_scope(tmp_path, "east", lambda: "sample-secret", provider)
    log = (tmp_path / "outbound.jsonl").read_text()
    assert "request" in log and "secret" not in log
