"""Check parcel geometry with the original pair headers, without touching a raster cell."""

import base64
import hashlib

import pytest
from sa_tools.registry import describe, execute
from test_change import Q, pair
from test_cli import invoke
from test_zonal import PARAMS, parcels
from test_zonal_gpkg import sample
from test_zonal_shp import shp


@pytest.mark.parametrize("mode", [{"band": 1}, {"grid_only": True}])
@pytest.mark.parametrize("kind", ["shp", "gpkg", "geojson"])
def test_K01_03_K18_03_zonal_preflight_reads_all_inputs_but_no_pixels(monkeypatch, kind, mode):
    a, b = pair()
    overlays = {
        "shp": shp(),
        "gpkg": [sample().model_copy(update={"gpkg_layer": "uncovered", "gpkg_id": "parcel_id"})],
        "geojson": [parcels([(0, -20, 20, 0), (20, -20, 40, 0)])],
    }[kind]
    args = mode | ({"source": 4547} if kind == "geojson" else {})
    batch = [a, *overlays, b]
    originals = [f.model_dump() for f in batch]

    def deny(*args):
        pytest.fail("unexpected pixel read")

    monkeypatch.setattr("sa_data.change.read_band", deny)
    monkeypatch.setattr("sa_data.bands.samples", deny)
    report = execute("rs.check_pair", args, batch)
    assert not report.error and not report.choice and report.outcome == "unchanged"
    content = report.result
    assert content["parcelCount"] == (3 if kind == "gpkg" else 2)
    assert content["source"] == 4547 and content["crs"] == 4547
    assert "未读取像元" in content["summary"] and "地块" in content["summary"]
    assert [item["name"] for item in content["inputs"]] == [a.name, b.name]
    assert [f.model_dump() for f in batch] == originals
    assert "archive" not in content and "stats" not in content
    for f, row in zip(overlays, content["parcelInputs"], strict=True):
        raw = f.content.encode() if kind == "geojson" else base64.b64decode(f.content)
        assert row == {"name": f.name, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    assert describe("rs.check_pair")["inputCounts"] == [2, 3]


@pytest.mark.parametrize(
    "case,problem", [("duplicate", "overlap"), ("noSource", "zonal_source"), ("crs", "source_conflict")]
)
def test_K01_03_K18_03_zonal_preflight_uses_the_execution_rules(case, problem):
    layer = parcels([(0, -20, 20, 0), (10 if case == "duplicate" else 20, -20, 40, 0)])
    inputs = [layer, *pair()]
    params = {"duplicate": PARAMS, "noSource": Q, "crs": Q | {"source": 4546}}[case]
    check = execute("rs.check_pair", {k: v for k, v in params.items() if k != "threshold"}, inputs)
    run = execute("rs.zonal", params, inputs)
    assert check.error == run.error == problem and check.notices == run.notices
    assert not check.result and not run.result


def test_K18_03_no_or_ambiguous_parcels_cannot_accept_a_source():
    params = {"band": 1, "source": 4547}
    layer = parcels([(0, -20, 20, 0)])
    for files in [pair(), [*pair(), layer, layer]]:
        assert execute("rs.check_pair", params, files).error == "zonal_input"


def test_K03_06_geo_package_identifier_choice_and_cli(tmp_path):
    files = [*pair(), sample()]
    waiting = execute("rs.check_pair", {"band": 1}, files)
    assert waiting.choice["kind"] == "gpkg_id" and not waiting.result
    args = [
        "rs.check_pair",
        "--params",
        '{"band":1}',
        "--gpkg-layer",
        "uncovered",
        "--gpkg-id",
        "parcel_id",
    ]
    for item in files:
        dest = tmp_path / item.name
        dest.write_bytes(base64.b64decode(item.content))
        args.extend(["--input", str(dest)])
    code, reply = invoke(*args)
    assert code == 0 and reply["results"][0]["result"]["parcelCount"] == 3
