"""Before percentage columns the change ZIP already recorded four validity rows."""

import hashlib
from contextlib import closing
from io import BytesIO
from zipfile import ZipFile

from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_change import pair
from test_lineage import run


def test_K01_05_K07_06_K18_03_reopen_three_columns_and_preserve_exact_bytes(tmp_path):
    app = Service(Project(tmp_path / "三列有效性.smartapp"))
    key = app.db.create()
    run(app, key, "比较两期影像，第1波段，阈值5", pair())
    saved = app.db.raster(key, 1, archive=True)
    output = BytesIO()
    with ZipFile(BytesIO(saved)) as bundle, ZipFile(output, "w") as writer:
        for tag in ("change.tif", "difference.tif", "pixels.csv"):
            writer.writestr(tag, bundle.read(tag))
        writer.writestr(
            "validity.csv",
            "class,pixels,area_m2\r\nvalid,5,500.0\r\nbeforeInvalid,1,100.0\r\n"
            "afterInvalid,1,100.0\r\nbothInvalid,1,100.0\r\n",
        )
    body = output.getvalue()
    digest = hashlib.sha256(body).hexdigest()
    with closing(app.db.connect()) as db, db:
        db.execute("INSERT INTO rasters(sha256,content) VALUES (?,?)", (digest, body))
        db.execute(
            "UPDATE chats SET entries=json_remove(entries,'$[0].resultStamp','$[0].layerStamp') WHERE id=?",
            (key,),
        )
        db.execute(
            "UPDATE versions SET result=json_set(json_remove(result,'$.metrics','$.rates',"
            "'$.validity','$.readback'),'$.rasterId',?) WHERE chat=? AND num=1",
            (digest, key),
        )
    reopened = Service(Project(app.db.path.parent))
    current = reopened.state(key, strict_result=True)["current"]
    assert "validity" not in current
    assert current["stats"]["valid"] == 5 and current["stats"]["invalid"] == 3
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
    assert reopened.db.raster(key, 1, archive=True) == body
