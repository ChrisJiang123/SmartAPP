"""A user can fix conflicting local options without enabling a model or writing on read."""

import json

import pytest
from fastapi.testclient import TestClient
from sa_gateway import vault
from sa_runtime import planner
from sa_server.api import create_app
from sa_spec.models import Issue


@pytest.mark.parametrize(
    "corruption",
    [
        b'{"writeMode":"ask","writeMode":"full"}',
        b'{"provider":"glm","policy":"D0","policy":"local"}',
        b'{"unknown":false}',
        b"\xff",
    ],
)
def test_K03_05_preference_recovery(tmp_path, monkeypatch, corruption):
    home = vault.Vault(tmp_path)
    home.path.write_bytes(corruption)

    def blocked(*args, **kwargs):
        pytest.fail("no access to credentials or model")

    monkeypatch.setattr(vault, "read_key", blocked)
    monkeypatch.setattr(vault.win32cred, "CredWrite", blocked)
    monkeypatch.setattr(vault.win32cred, "CredDelete", blocked)
    monkeypatch.setattr(planner, "confirm_scope", blocked)
    with pytest.raises(Issue, match="^preferences$"):
        planner.Planner(home)("离水源 500 米以内的地块有哪些", None, False)
    origin = "http://testserver"
    app = create_app(tmp_path, origin, "test")
    with TestClient(app, headers={"origin": origin, "authorization": "Bearer test"}) as client:
        endpoint = "/api/preferences"
        assert client.get(endpoint).status_code == 409
        assert client.get(endpoint + "?recovery=true").json() == {"invalid": True}
        assert home.path.read_bytes() == corruption and not home.audit.exists()
        monkeypatch.setattr(vault, "read_key", lambda: "stored")
        valid = {"provider": "local", "policy": "local", "writeMode": "ask"}
        expected = {**valid, "configured": True}
        assert client.post(endpoint, json=valid).raise_for_status().json() == expected
        assert json.loads(home.path.read_bytes()) == valid
        assert client.get(endpoint + "?recovery=true").json() == expected
        assert planner.Planner(home)("离水源 500 米以内的地块有哪些", None, False).action == "query"
