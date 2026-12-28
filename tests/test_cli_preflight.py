"""Reject contradictory input settings and ambiguous JSON before reading any file."""

import json

import pytest
from test_cli import invoke
from test_gis import Q


@pytest.mark.parametrize("field", ["radius", r"r\u0061dius"])
def test_K03_02_K03_06_duplicate_in_batch_rejected_before_io(tmp_path, field):
    missing = tmp_path / "未读取.geojson"
    encoded = json.dumps(Q)
    bad = encoded[:-1] + ',"' + field + '":123}'
    status, response = invoke(
        "gis.near", "--params", "[" + encoded + "," + bad + "]", "--input", str(missing), str(missing)
    )
    assert status == 1 and response == {"error": "params"} and not missing.exists()


@pytest.mark.parametrize(
    "flags", [["--source-epsg", "4547"], ["--xy-order", "EN"], ["--encoding", "gbk"]]
)
def test_K03_06_no_silently_ignored_csv_options(flags, tmp_path):
    for suffix in ["geojson", "tif"]:
        paths = [str(tmp_path / f"{v}.{suffix}") for v in range(2)]
        code, result = invoke(
            "gis.near", "--params", json.dumps(Q), "--input", *paths, "--dry-run", *flags
        )
        assert code == 1 and result == {"error": "params"}
    code, result = invoke("gis.buffer", "--params", json.dumps(Q), "--sample", *flags)
    assert code == 1 and result == {"error": "params"}


@pytest.mark.parametrize("bad", ["-1", "0", "999999", "11111"])
def test_K02_02_K03_06_bad_source_code_before_read(bad, tmp_path):
    code, result = invoke(
        "data.check",
        "--params",
        "{}",
        "--input",
        str(tmp_path / "坐标.csv"),
        "--source-epsg",
        bad,
        "--dry-run",
    )
    assert code == 1 and result == {"error": "crs"}


def test_K03_06_valid_encoding_and_crs_dry_run_paths_do_not_exist(tmp_path):
    code, result = invoke(
        "data.check",
        "--params",
        "{}",
        "--input",
        str(tmp_path / "坐标.csv"),
        "--source-epsg",
        "4547",
        "--encoding",
        "gb18030",
        "--xy-order",
        "NE",
        "--dry-run",
    )
    assert not code and result["dryRun"] and result["inputs"] == 1
    code, result = invoke(
        "data.check",
        "--params",
        "{}",
        "--input",
        str(tmp_path / "地块.shp"),
        "--encoding",
        "gbk",
        "--dry-run",
    )
    assert not code and result["dryRun"] and result["inputs"] == 1


def test_K03_06_zip_resolves_flag_targets_only_during_execution(tmp_path):
    import base64

    from test_archive import sample_zip, zipped

    path = tmp_path / "资料.zip"
    args = ["data.summary", "--input", str(path), "--params", "{}", "--encoding", "gbk"]
    assert invoke(*args, "--dry-run")[0] == 0
    path.write_bytes(base64.b64decode(sample_zip().content))
    assert invoke(*args) == (1, {"error": "params"})
    path.write_bytes(
        base64.b64decode(zipped({"点.csv": "id,E,N,EPSG\n1,500000,3300000,4547".encode("gbk")}).content)
    )
    assert invoke(*args)[0] == 0
    code, reply = invoke("data.unpack", *args[1:])
    assert code == 0 and reply["results"][0]["result"]["files"][0]["codec"] == "gbk"
