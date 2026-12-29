"""A failed unpack is a completed conversation turn, even on a fresh chat."""

import pytest
from sa_agent.work import Service
from sa_spec import zh
from sa_spec.models import File
from sa_tools.project import Project
from test_archive import sample_zip, zipped
from test_lineage import run


@pytest.mark.parametrize(
    ("source", "reason"),
    [
        (File(name="损坏.zip", content="YQ=="), "zip_invalid"),
        (zipped({"错误.txt": b"text"}), "zip_member"),
        (zipped({"a.tif": b"a", "b.tif": b"b"}), "zip_order"),
        (zipped({"a/a.shp": b"a", "b/a.dbf": b"b"}), "zip_group"),
        (zipped({str(i) + ".csv": b"1" for i in range(11)}), "zip_limit"),
    ],
)
def test_K01_03_K01_04_recover_from_archive_error(tmp_path, source, reason):
    path = tmp_path / "解压.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    text = "离水源500米以内的地块有哪些"
    failed = run(app, key, text, [source])
    assert not failed["current"] and not failed["pending"]
    assert failed["entries"][-1]["answer"] == zh.ERRORS[reason]
    app = Service(Project(path))
    first = run(app, key, text, [sample_zip()])["current"]
    assert first["count"] == 73 and first["version"] == 1
    again = run(app, key, text, [source])
    assert again["current"] == first and again["entries"][-1]["answer"] == zh.ERRORS[reason]
    resumed = run(app, key, "改成800米")
    assert resumed["current"]["version"] == 2 and resumed["current"]["query"]["radius"] == 800
