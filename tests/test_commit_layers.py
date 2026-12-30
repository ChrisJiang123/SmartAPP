"""A new version must not reference an incomplete output at commit time."""

import pytest
from sa_agent.work import Service
from test_change import pair
from test_lineage import run
from test_ndvi import scene
from test_project_commit import install_fault, restore, snapshot, start
from test_uncovered import dataset


@pytest.mark.parametrize("fault", ["short", "missing", "key", "empty", "tail", "type"])
@pytest.mark.parametrize("kind", ["vector", "ndvi", "change"])
def test_K01_04_K01_05_K18_03_commit_checks_layer_after_the_final_write(tmp_path, fault, kind):
    project, key, state = start(tmp_path)
    before = snapshot(project)
    table = "vector_exports" if kind == "vector" else "rasters"
    statements = {
        "short": f"UPDATE {table} SET content=substr(content,1,length(content)-1)",
        "missing": f"DELETE FROM {table}",
        "key": f"UPDATE {table} SET sha256='other'",
        "empty": f"UPDATE {table} SET content=x''",
        "tail": f"UPDATE {table} SET content=CAST(content || x'00' AS BLOB)",
        "type": f"UPDATE {table} SET content=CAST(content AS TEXT)",
    }
    install_fault(project, "AFTER UPDATE ON chats", statements[fault])
    command, files = {
        "vector": ("半径10米缓冲区，导出未覆盖面", dataset()),
        "ndvi": ("求NDVI", [scene()]),
        "change": ("比较两期影像，第1波段，阈值5", pair()),
    }[kind]
    failed = run(Service(project), key, command, files)
    assert failed["current"] == state["current"]
    assert "核对备份" in failed["entries"][-1]["answer"]
    assert "version" not in failed["entries"][-1]
    after = snapshot(project)
    for name in before.keys() - {"chats"}:
        assert before[name] == after[name]
    restore(project)
    assert run(Service(project), key, "重做")["current"]["version"] == 2
    valid = run(Service(project), key, command, files)["current"]
    assert valid["version"] == 3
    assert len(snapshot(project)[table]) == 1
