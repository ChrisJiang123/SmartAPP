"""Even a valid file cannot be attributed to a version with the wrong source batch."""

from contextlib import closing

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_uncovered import dataset


@pytest.mark.parametrize("kind", ["buffer", "ndvi", "change"])
@pytest.mark.parametrize(
    "fault", ["missing", "wrong", "no-receipt", "invalid", "swapped", "wrong-command"]
)
def test_K01_04_K01_05_K18_03_layer_checks_its_own_inputs_and_command(tmp_path, kind, fault):
    db = Project(tmp_path / "独立批次.smartapp")
    app = Service(db)
    key = db.create()
    command, files = {
        "buffer": ("半径10米缓冲区，导出未覆盖面", dataset()),
        "ndvi": ("求NDVI", [scene()]),
        "change": ("比较两期影像，第1波段，阈值5", pair()),
    }[kind]
    first = run(app, key, command, files)["current"]
    second = run(app, key, command, files)["current"]
    assert first["dataset"] != second["dataset"]

    def read(version):
        if kind == "buffer":
            return db.uncovered(key, version)
        return db.raster(key, version, archive=kind == "change")

    intact = read(2)
    assert read(1)
    with closing(db.connect()) as conn, conn:
        if fault == "wrong-command":
            conn.execute("UPDATE actions SET command='other' WHERE num=1")
        else:
            sql = {
                "missing": "DELETE FROM inputs WHERE id=?",
                "wrong": "UPDATE source_hashes SET sources='[]' WHERE id=?",
                "no-receipt": "DELETE FROM source_hashes WHERE id=?",
                "invalid": "UPDATE inputs SET files='{}' WHERE id=?",
                "swapped": "UPDATE inputs SET files=json_set(files,'$[0].name','另一个文件') WHERE id=?",
            }[fault]
            conn.execute(sql, (first["dataset"],))
    with pytest.raises(Issue, match="integrity"):
        read(1)
    assert read(2) == intact
