import queue
from unittest.mock import Mock

import pytest
from sa_runtime.engine import (
    Engine,
    EngineError,
    configure,
    environment,
    translate,
    verify_binary,
    verify_tools,
)


def test_K17_01_K17_07_events():
    event = translate({"method": "item/agentMessage/delta", "params": {"delta": "你好"}})
    assert (event.kind, event.text) == ("text", "你好")
    assert (
        translate({"method": "turn/completed", "params": {"turn": {"status": "completed"}}}).kind
        == "done"
    )


def test_K17_02_tools():
    tools = [
        {
            "name": "mcp__smartapp",
            "type": "namespace",
            "tools": [{"name": "run_job", "type": "function"}],
        }
    ]
    verify_tools(tools, {"run_job"})
    questions = {
        "name": "message_user",
        "type": "namespace",
        "tools": [{"name": "request_user_input", "type": "function"}],
    }
    verify_tools([questions, *tools], {"run_job"})
    questions["tools"].append({"name": "shell", "type": "function"})
    with pytest.raises(EngineError):
        verify_tools([questions, *tools], {"run_job"})
    with pytest.raises(EngineError):
        verify_tools(tools + [{"type": "shell"}], {"run_job"})
    tools[0]["tools"].append({"type": "function", "name": "shell"})
    with pytest.raises(EngineError):
        verify_tools(tools, {"run_job"})


def test_K17_03_isolated(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "dummy")
    env = environment(tmp_path, "once")
    assert "OPENAI_API_KEY" not in env
    assert env["CODEX_HOME"] == str(tmp_path / "engine")
    configure(tmp_path, 2345, tmp_path / "空 格", tmp_path / "程序")
    assert "project_doc_max_bytes = 0" in (tmp_path / "engine/config.toml").read_text("utf-8")


def test_K17_04_config_warning_aborts():
    engine = object.__new__(Engine)
    engine.inbox = queue.Queue()
    engine.proc = Mock()
    engine.proc.poll.return_value = None
    engine.inbox.put({"method": "configWarning", "params": {"message": "Invalid configuration"}})
    with pytest.raises(EngineError):
        engine.wait(lambda _: True)
    engine.proc.terminate.assert_called_once()


def test_K17_06_modified_binary(tmp_path):
    p = tmp_path / "codex.exe"
    p.write_bytes(b"invalid")
    with pytest.raises(EngineError):
        verify_binary(p)
