"""A historical rounding warning must never redirect a download to a newer map."""

import base64
import hashlib
import shutil

from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_archive_area_loss import boundary, export, saved, strip
from test_lineage import run


def test_K01_04_K11_03_K18_03_original_parcel_archive_in_a_project_copy(tmp_path):
    path = tmp_path / "河流.smartapp"
    app, key, first = saved(path, boundary(strip(9 + 1 / 262144, 1, 256)))
    original, rows = export(app, key)
    assert rows[0]["percent"] == "100.0" and first["remaining"] == 1 / 1024
    record = run(app, key, "导出地块覆盖包")["entries"][-1]
    assert "实际仍有部分未覆盖" in record["answer"]
    changed = run(app, key, "把缓冲区的半径改到 20 米，并导出成果包")
    second = changed["current"]
    assert second["remaining"] == 0 and "舍入" not in changed["entries"][-1]["answer"]
    stored = changed["entries"][-1]["bufferBundle"]
    old = record["bufferBundle"]
    assert stored["sha256"] != old["sha256"]

    copy = shutil.copytree(path, tmp_path / "另存.smartapp")
    reopened = create_app(tmp_path, "http://testserver", "local", project=copy)
    restored = reopened.state.service
    checked = run(restored, key, "下载第1版的缓冲区成果包")
    assert checked["current"] == second
    item = checked["entries"][-1]
    assert item["bufferBundle"] == old and item["answer"] == record["answer"]
    with TestClient(reopened, headers={"authorization": "Bearer local"}) as client:
        link = f"/api/chats/{key}/version/1/buffer"
        assert client.get(link, params={"sha256": stored["sha256"]}).status_code == 409
        content = client.get(link, params={"sha256": old["sha256"]}).raise_for_status().content
        assert content == base64.b64decode(original.result["archive"])
        assert hashlib.sha256(content).hexdigest() == old["sha256"]
    assert run(restored, key, "撤销")["current"] == first
    assert run(restored, key, "重做")["current"] == second
    summary = run(restored, key, "核对本次对话")["entries"][-1]["audit"]
    assert summary["archiveReferences"] == 3 and summary["versions"] == 2
    assert len(app.db.read(key)["entries"]) == 3
