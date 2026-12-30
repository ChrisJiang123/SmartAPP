"""Reject incorrect fixtures and private endpoint confusion before the first chat."""

import json

import httpx
import installed_benchmark as bench
import pytest


@pytest.mark.parametrize(
    "address",
    [
        "https://127.0.0.1:80",
        "http://127.0.0.1:0",
        "http://127.0.0.1:65536",
        "http://localhost:5678",
        "http://127.0.0.1:12/elsewhere",
        "http://127.0.0.1:32@example.test",
        "http://127.0.0.1:80?redirect=1",
        "http://127.0.0.1:８１",
        "",
    ],
)
def test_K18_03_local_installed_replay_reject_other_endpoints(address):
    with pytest.raises(ValueError):
        bench.local(address)
    assert bench.local("http://127.0.0.1:5678") == "http://127.0.0.1:5678"


def test_K07_03_invalid_benchmark_is_rejected_before_starting(monkeypatch, tmp_path):
    def never(*args, **kwargs):
        pytest.fail("unexpected process")

    monkeypatch.setattr(bench.subprocess, "Popen", never)
    bad = tmp_path / "private.jsonl"
    bad.write_bytes(b"private")
    with pytest.raises(ValueError, match="摘要"):
        bench.run(tmp_path, bad)


@pytest.mark.parametrize("state", [False, True])
def test_K07_03_K18_03_silent_wrong_result_cannot_pass_the_trial(state):
    asked = "不要计算，私有内容"
    case = {"id": "secret", "ask": asked, "expect": {"behavior": "block"}}
    seen = []

    def handler(request):
        seen.append(request.url.path)
        if request.url.path == "/api/chats":
            return httpx.Response(200, json={"id": "chat"})
        if request.url.path == "/api/chats/chat/say":
            assert json.loads(request.content) == {"text": asked, "files": []}
            return httpx.Response(200, json={"accepted": True})
        assert request.url.path == "/api/chats/chat"
        return httpx.Response(
            200, json={"current": {"version": 1} if state else None, "pending": None, "busy": False}
        )

    with httpx.Client(
        base_url="http://127.0.0.1:5678", transport=httpx.MockTransport(handler)
    ) as client:
        result = bench.measure(client, [case])
    assert len(seen) == 3 and result["total"] == 1 and not result["passed"]
    assert result["blocked"] == int(not state) and result["failedLines"] == ([1] if state else [])
    assert "secret" not in str(result) and asked not in str(result)


def test_K18_03_isolated_child_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("SMARTAPP_DATA", "real user")
    monkeypatch.setenv("UNRELATED_SECRET", "secret")
    env = bench.environment(tmp_path / "app", tmp_path)
    assert (
        "UNRELATED_SECRET" not in env
        and "secret" not in str(env)
        and env["SMARTAPP_DATA"] == str(tmp_path)
    )
    assert env["SMARTAPP_UI"] == str(tmp_path / "app" / "dist")
