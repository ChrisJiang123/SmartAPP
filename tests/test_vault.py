from sa_gateway import vault
from sa_gateway.vault import Preferences, Vault


def test_K08_03_vault_never_persists_key(tmp_path, monkeypatch):
    monkeypatch.setattr(vault, "TARGET", "SmartApp/test/in-memory")
    data = {}
    monkeypatch.setattr(vault.win32cred, "CredWrite", lambda d, _: data.update(d))
    monkeypatch.setattr(vault.win32cred, "CredRead", lambda *_: data)
    store = Vault(tmp_path)
    result = store.save(Preferences(provider="glm", policy="D0", key="test-secret"))
    assert result["configured"] and store.authorize() == "test-secret"
    assert "test-secret" not in str(result) + store.path.read_text() + store.audit.read_text()
