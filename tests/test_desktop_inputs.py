"""The desktop workflow must keep every synthetic input and its original role."""

from pathlib import Path


def test_K18_03_desktop_inputs_build_in_one_pass():
    from desktop_inputs import inputs

    data = inputs()
    assert set(data) == {
        "files",
        "longShape",
        "unicodeShape",
        "shapeFiles",
        "transferPoints",
        "scenes",
        "raster",
        "rareInvalid",
        "fineGrid",
        "unlabelled",
        "misaligned",
        "pair",
        "thresholdPair",
        "tangent",
        "sparsePair",
        "rectangular",
        "survey",
        "commonPoints",
        "gpkgFixture",
        "staleParcel",
        "gpkgBatch",
        "badFields",
        "damagedLayer",
        "siteBatch",
        "idSet",
        "crossingSet",
        "guideInput",
        "regions",
        "shapePair",
        "zonesPackage",
        "zippedInput",
        "tiny",
    }
    assert data["damagedLayer"]["name"].endswith(".gpkg")
    assert data["damagedLayer"]["content"] != data["gpkgBatch"][1]["content"]
    assert data["rareInvalid"]["name"].endswith(".tif")
    assert data["fineGrid"]["name"].endswith(".tif")
    assert len(data["rectangular"]) == 4
    assert [row["name"] for row in data["files"]] == ["地块.geojson", "水源.geojson"]
    assert [f["name"] for f in data["tangent"]] == ["水源.geojson", "地块.geojson"]
    assert data["tangent"] != data["files"]
    assert [f["name"] for f in data["sparsePair"]] == ["前期.tif", "后期.tif"]
    assert [f["name"] for f in data["thresholdPair"]] == ["前期.tif", "后期.tif"]
    assert data["thresholdPair"] != data["pair"]
    assert data["thresholdPair"] != data["sparsePair"]
    assert len(data["pair"]) == len(data["scenes"]) == len(data["misaligned"]) == 2
    assert all(isinstance(data[k], str) and data[k] for k in ("survey", "commonPoints", "tiny"))
    assert "x,y,z" in data["survey"] and "0.0000001" in data["tiny"]


def test_K18_03_single_fixture_process():
    script = (Path(__file__).parent / "desktop.mjs").read_text("utf-8")
    assert script.count("tests/desktop_inputs.py") == 1
