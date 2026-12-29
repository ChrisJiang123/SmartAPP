"""Archive summaries in the CLI must not imply chronological order."""

import base64

import pytest
from test_archive import zipped
from test_cli import invoke
from test_ndvi import scene


@pytest.mark.parametrize(
    "opts", [("--encoding", "gbk"), ("--source-epsg", "4326"), ("--xy-order", "EN")]
)
def test_K18_03_K01_03_summary_with_archive_choices(tmp_path, opts):
    path = tmp_path / "影像和点.zip"
    raster = base64.b64decode(scene().content)
    data = base64.b64decode(
        zipped({"晚.tif": raster, "早.tif": raster, "点.csv": b"id,E,N\na,120,30\n"}).content
    )
    args = ("--input", str(path), *opts)
    command = ("data.summary", "--params", "{}")
    status, plan = invoke(*command, *args, "--dry-run")
    assert status == 0 and plan["inputs"] is None and not path.exists()
    path.write_bytes(data)
    status, reply = invoke(*command, *args)
    assert status == 0, reply
    layers = reply["results"][0]["result"]["layers"]
    assert [x["name"] for x in layers] == ["晚.tif", "早.tif", "点.csv"]
    assert path.read_bytes() == data


@pytest.mark.parametrize(
    "params,issues",
    [
        ('[{"summary_only":true},{},{"summary_only":true}]', [None, "zip_order", None]),
        ('[{},{"summary_only":true}]', ["zip_order", None]),
    ],
)
def test_K18_03_K01_03_mixed_batch_preserves_order_guards(tmp_path, params, issues):
    path = tmp_path / "资料.zip"
    img = base64.b64decode(scene().content)
    data = base64.b64decode(
        zipped({"B.tif": img, "A.tif": img, "点.csv": b"id,E,N\na,120,30\n"}).content
    )
    path.write_bytes(data)
    status, reply = invoke(
        "data.unpack", "--params", params, "--input", str(path), "--encoding", "utf-8"
    )
    assert status == 1
    assert [r["error"] for r in reply["results"]] == issues
    for result in reply["results"]:
        if not result["error"]:
            assert len(result["result"]["files"]) == 3
    assert path.read_bytes() == data
