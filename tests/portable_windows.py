"""Pass one generated, temporary test project between two Windows CI machines.

No path supplied by a user is ever collected. Each run creates its own inputs.
The archive travels as a job output, never as a committed file or build artifact.
"""

import base64
import hashlib
import io
import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from sa_agent.work import Service
from sa_server.api import create_app
from sa_tools.project import Project, ProjectRef, fingerprint
from sa_tools.registry import execute
from test_lineage import run
from test_uncovered import dataset

MEMBERS = ("data/", "deliverables/", "agents/", "project.db")


def make() -> str:
    with TemporaryDirectory() as tmp:
        src = Path(tmp) / "源.smartapp"
        app = Service(Project(src))
        chat = app.db.create()
        assert run(app, chat, "半径10米缓冲区", dataset())["current"]["covered"] == 2000
        assert run(app, chat, "导出未覆盖面")["current"]["remaining"] == 8000
        assert run(app, chat, "把标题改成河岸复核")["current"]["version"] == 3
        assert run(app, chat, "撤销")["current"]["version"] == 2
        assert {p.name for p in src.iterdir()} == {s.rstrip("/") for s in MEMBERS}
        assert all(not any((src / d).iterdir()) for d in MEMBERS[:-1])
        blob = io.BytesIO()
        with ZipFile(blob, "w", compression=ZIP_DEFLATED) as z:
            for name in MEMBERS:
                z.write(src / name, name)
        raw = blob.getvalue()
        return hashlib.sha256(raw).hexdigest() + ":" + base64.b64encode(raw).decode("ascii")


def consume(payload: str) -> None:
    digest, sep, data = payload.partition(":")
    if not sep:
        raise ValueError
    raw = base64.b64decode(data, validate=True)
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError
    with TemporaryDirectory() as tmp:
        home = Path(tmp) / "本机设置"
        home.mkdir()
        dest = Path(tmp) / "另一目录" / "河岸 副本.smartapp"
        dest.mkdir(parents=True)
        with ZipFile(io.BytesIO(raw)) as z:
            if tuple(z.namelist()) != MEMBERS:
                raise ValueError
            for name in MEMBERS[:-1]:
                (dest / name).mkdir()
            (dest / "project.db").write_bytes(z.read("project.db"))
        svc: Service = create_app(home, "http://testserver", "unit", project=dest).state.service
        [chat] = svc.db.chats()
        k = chat["id"]
        assert svc.state(k)["current"]["version"] == 2
        assert svc.db.lineage(k, 2)[0]["sources"] == fingerprint(dataset())
        ref = ProjectRef(svc.db.path, k)
        result = execute("gis.buffer_archive", {"version": 2}, [], workspace=ref)
        assert not result.error and result.result["uncovered"]
        assert run(svc, k, "重做")["current"]["query"]["title"] == "河岸复核"
        assert run(svc, k, "改成20米")["current"]["covered"] == 4000
        assert run(svc, k, "核对本次对话")["entries"][-1]["audit"]["versions"] == 4
        assert not (home / "SmartApp.smartapp").exists()
        print("project verified: reopened, inputs matched, archived, redone and edited")


if __name__ == "__main__":
    if sys.argv[1:] == ["make"]:
        transfer = make()
        with Path(os.environ["GITHUB_OUTPUT"]).open("a", encoding="ascii") as output:
            print(f"project={transfer}", file=output)
    elif sys.argv[1:] == ["check"]:
        consume(os.environ["SMARTAPP_TEST_TRANSFER"])
    else:
        raise SystemExit(2)
