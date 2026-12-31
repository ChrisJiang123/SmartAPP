"""The downloadable table and map answer describe the same small rectangle."""

import csv
import hashlib
import io
import zipfile

from fastapi.testclient import TestClient
from sa_server.api import create_app
from test_buffer_small_area import narrow
from test_lineage import run


def test_K01_04_K03_04_K11_03_K18_03_area_after_export_and_reopen(tmp_path):
    api = create_app(tmp_path, "http://testserver", "local")
    app = api.state.service
    key = app.db.create()
    initial = run(app, key, "学校周边300米缓冲区，按平方公里显示", narrow(1.5))
    first = initial["current"]
    changed = run(app, key, "把缓冲区的半径改到 80 米，并导出成果包")
    second = changed["current"]
    assert first["version"] == 1 and second["version"] == 2 and second["query"]["radius"] == 80
    assert first["covered"] == second["covered"] == 1.5
    for state in [initial, changed]:
        assert "约 0.0000015 平方公里。" in state["entries"][-1]["answer"]
    package = changed["entries"][-1]["bufferBundle"]
    assert package["version"] == 2
    reopened = create_app(tmp_path, "http://testserver", "local")
    app = reopened.state.service
    assert run(app, key, "撤销")["current"] == first
    probe = run(app, key, "地块0的覆盖面积是多少平方公里")
    assert "约为 0.0000015 平方公里。" in probe["entries"][-1]["answer"]
    assert run(app, key, "重做")["current"] == second
    with TestClient(reopened, headers={"authorization": "Bearer local"}) as client:
        path = f"/api/chats/{key}/version/2/buffer"
        binary = client.get(path, params={"sha256": package["sha256"]}).raise_for_status().content
        assert hashlib.sha256(binary).hexdigest() == package["sha256"]
        with zipfile.ZipFile(io.BytesIO(binary)) as archive:
            rows = list(csv.DictReader(io.StringIO(archive.read("parcels.csv").decode("utf-8-sig"))))
            assert len(rows) == 1 and rows[0]["parcel_id"] == "0"
            assert float(rows[0]["area_m2"]) == float(rows[0]["covered_m2"]) == 1.5
            assert float(rows[0]["uncovered_m2"]) == 0
    check = run(app, key, "核对本次对话")["entries"][-1]["audit"]
    assert check["versions"] == 2 and check["archiveReferences"] == 1
