"""Optional local retention, bound to the exact project database the user reviewed."""

import threading
from pathlib import Path
from uuid import uuid4

from pydantic import Field
from sa_spec.models import Issue, Json, Strict
from sa_spec.settings import read_settings

from sa_tools.project import ProjectRef
from sa_tools.registry import execute


class RetentionChoice(Strict):
    days: int | None = Field(gt=0)
    confirmed: bool


class LocalSetting(Strict):
    days: int | None = Field(gt=0)
    device: int
    inode: int


class Retention:
    def __init__(self, project_db: Path, *, setting: Path | None = None):
        self.db = project_db
        self.path = setting or self.db.parent.parent / "retention.json"
        self.lock = threading.Lock()
        self.days: int | None = None
        self.removed = 0
        self.failed = False
        if not self.path.exists():
            return
        try:
            policy = LocalSetting.model_validate(read_settings(self.path.read_bytes()))
            if not policy.days:
                return
            if policy != self.bind(policy.days):
                raise Issue("project_scope")
            self.days = policy.days
            outcome = execute(
                "project.expire", {}, [], workspace=ProjectRef(self.db, "", retention_days=self.days)
            )
            self.failed = bool(outcome.error or outcome.result.get("checkpointPending"))
            self.removed = outcome.result.get("cleared", 0)
        except (ValueError, OSError):
            self.failed = True

    def bind(self, days: int | None) -> LocalSetting:
        st = self.db.stat()
        if days and (
            not st.st_ino
            or self.db.is_symlink()
            or self.db.parent.is_symlink()
            or self.db.parent.is_junction()
            or st.st_nlink != 1
        ):
            raise Issue("project_scope")
        return LocalSetting(days=days, device=st.st_dev, inode=st.st_ino)

    def status(self) -> Json:
        return {"days": self.days, "removed": self.removed, "failed": self.failed}

    def configure(self, choice: RetentionChoice) -> Json:
        if not choice.confirmed:
            raise Issue("denied")
        with self.lock:
            setting = self.bind(choice.days)
            temp = self.path.with_suffix("." + uuid4().hex + ".tmp")
            try:
                temp.write_text(setting.model_dump_json(), encoding="utf8")
                temp.replace(self.path)
            finally:
                temp.unlink(missing_ok=True)
            self.days = setting.days
            self.failed = False
            return self.status()
