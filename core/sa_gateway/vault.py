import json
import threading
from pathlib import Path
from typing import Literal

import pywintypes  # type: ignore[import-untyped]
import win32cred  # type: ignore[import-untyped]
from pydantic import Field, SecretStr
from sa_spec.models import Json, Strict
from sa_spec.settings import read_settings

TARGET = "SmartApp/GLM/standard"


class Preferences(Strict):
    provider: Literal["local", "glm"] = "local"
    policy: Literal["local", "D0"] = "local"
    key: SecretStr | None = Field(default=None, max_length=512)
    forget: bool = False
    writeMode: Literal["ask", "project", "full"] = "ask"


def read_key() -> str:
    try:
        blob = win32cred.CredRead(TARGET, win32cred.CRED_TYPE_GENERIC, 0)["CredentialBlob"]
    except pywintypes.error as exc:
        if exc.winerror == 1168:
            return ""
        raise
    return bytes(blob).decode("utf-8")


class Vault:
    def __init__(self, folder: Path) -> None:
        self.path = folder / "preferences.json"
        self.audit = folder / "outbound.jsonl"
        self.lock = threading.RLock()

    def get(self) -> Json:
        with self.lock:
            try:
                stored = read_settings(self.path.read_bytes())
            except FileNotFoundError:
                stored = {}
            # Credentials and requests to delete them exist only in incoming requests.
            if stored.keys() - {"provider", "policy", "writeMode"}:
                raise ValueError
            prefs = Preferences.model_validate(stored)
            return {
                "provider": prefs.provider,
                "policy": prefs.policy,
                "writeMode": prefs.writeMode,
                "configured": bool(read_key()),
            }

    def save(self, prefs: Preferences) -> Json:
        with self.lock:
            if prefs.forget:
                if read_key():
                    win32cred.CredDelete(TARGET, win32cred.CRED_TYPE_GENERIC, 0)
                prefs = Preferences(writeMode=prefs.writeMode)
            elif prefs.key:
                key = prefs.key.get_secret_value().strip()
                if not key or not key.isascii() or not key.isprintable() or " " in key:
                    raise ValueError
                win32cred.CredWrite(
                    {
                        "Type": win32cred.CRED_TYPE_GENERIC,
                        "TargetName": TARGET,
                        "UserName": "SmartApp",
                        "CredentialBlob": key.encode("utf-8"),
                        "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
                    },
                    0,
                )
            data = {"provider": prefs.provider, "policy": prefs.policy, "writeMode": prefs.writeMode}
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(data), "utf-8")
            tmp.replace(self.path)
            record(self.audit, "preferences", prefs.policy)
            record(self.audit, "fileAccess", prefs.writeMode)
            return self.get()

    def authorize(self) -> str:
        with self.lock:
            current = self.get()
            if current["provider"] == "glm" and current["policy"] == "D0" and current["configured"]:
                return read_key()
            raise PermissionError


def record(file: Path, action: str, level: str) -> None:
    from datetime import UTC, datetime

    with file.open("a", encoding="utf-8") as f:
        f.write(
            json.dumps({"time": datetime.now(UTC).isoformat(), "event": action, "level": level}) + "\n"
        )
