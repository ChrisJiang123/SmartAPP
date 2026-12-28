import json
import subprocess
from pathlib import Path

import pytest
from sa_gateway import vault
from sa_gateway.vault import Preferences, Vault


def test_K03_05_default_and_preserved_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(vault, "read_key", lambda: "")
    store = Vault(tmp_path)
    assert store.get()["writeMode"] == "ask"
    store.path.write_text('{"provider":"local","policy":"local"}', encoding="utf8")
    assert store.get()["writeMode"] == "ask"
    for mode in ("project", "full", "ask"):
        saved = store.save(Preferences.model_validate({"writeMode": mode}))
        assert saved["writeMode"] == Vault(tmp_path).get()["writeMode"] == mode
    with pytest.raises(ValueError):
        Preferences.model_validate({"writeMode": "external"})
    logs = [json.loads(line) for line in store.audit.read_text().splitlines()]
    assert [r["level"] for r in logs if r["event"] == "fileAccess"] == ["project", "full", "ask"]


def test_K03_05_desktop_gate(tmp_path):
    subprocess.run(["node", str(Path("tests/write-access.cjs")), str(tmp_path)], check=True)
