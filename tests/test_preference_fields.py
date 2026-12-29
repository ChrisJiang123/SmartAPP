"""A repeated setting cannot grant write, cloud or credential access."""

import pytest
from fastapi.testclient import TestClient
from sa_gateway import vault
from sa_server.api import create_app

DUPLICATES = [
    b'{"writeMode":"ask","writeMode":"full"}',
    b'{"provider":"local","provider":"glm","policy":"D0"}',
    rb'{"writeMode":"ask","write\u004dode":"project"}',
    b'{"policy":"local","policy":"D0"}',
    b'{"forget":false,"forget":true}',
    b'{"key":"one","key":"two"}',
]


@pytest.mark.parametrize("raw", DUPLICATES)
def test_K03_05_duplicate_preferences_not_authorized(tmp_path, monkeypatch, raw):
    def blocked(*a, **kw):
        pytest.fail("unexpected access to credential storage")

    monkeypatch.setattr(vault, "read_key", blocked)
    monkeypatch.setattr(vault.win32cred, "CredWrite", blocked)
    monkeypatch.setattr(vault.win32cred, "CredDelete", blocked)
    home = vault.Vault(tmp_path)
    home.path.write_bytes(raw)
    with pytest.raises(ValueError):
        home.get()
    with pytest.raises(ValueError):
        home.authorize()
    origin = "http://testserver"
    app = create_app(tmp_path, origin, "test")
    with TestClient(app, headers={"origin": origin, "authorization": "Bearer test"}) as c:
        assert c.get("/api/preferences").status_code == 409
        reply = c.post("/api/preferences", content=raw, headers={"content-type": "application/json"})
        assert reply.status_code == 422 and raw not in reply.content
    assert home.path.read_bytes() == raw and not home.audit.exists()
