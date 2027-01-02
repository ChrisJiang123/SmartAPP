"""Read each unstamped index against its own image within the project snapshot."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project, ProjectRef
from sa_tools.registry import execute
from test_legacy_index_range import invalid_index, old_index
from test_lineage import run
from test_ndvi import scene


@pytest.mark.parametrize(
    "edit",
    [
        "json_set(result,'$.stats.mean',0.5)",
        "json_set(result,'$.stats.min',-0.8)",
        "json_set(result,'$.stats.max',0.7)",
        "json_set(result,'$.stats.windows',2)",
        "json_set(result,'$.width',1,'$.height',4)",
    ],
)
def test_K01_05_K07_06_K18_03_plausible_early_values_do_not_replace_observations(tmp_path, edit):
    invalid_index(tmp_path, edit)


def test_K01_05_K07_06_K18_03_read_early_tiles_only_without_result_receipt(tmp_path, monkeypatch):
    from sa_data import ndvi_review

    app = Service(Project(tmp_path / "旧影像.smartapp"))
    key = app.db.create()
    source = scene(red=[[1, 0, -1]], nir=[[3, 0, 3]])
    first = run(app, key, "求NDVI", [source])["current"]
    image = app.db.raster(key, 1)
    stats = first["stats"]
    assert (stats["valid"], stats["zero"], stats["outside"], stats["mean"]) == (2, 1, 1, 1.25)
    calls = []
    verify = ndvi_review.verify_saved_index

    def record(stream, width, height, stats):
        calls.append((width, height, stream.writable()))
        return verify(stream, width, height, stats)

    monkeypatch.setattr(ndvi_review, "verify_saved_index", record)
    assert app.state(key, strict_result=True)["current"] == first
    assert app.db.raster(key, 1) == image and not calls
    old_index(app.db, key, 1, "json_remove(result,'$.readback','$.validity','$.pixelReport')")
    assert app.state(key, strict_result=True)["current"]["stats"] == stats
    assert calls and set(calls) == {(3, 1, False)}
    assert not execute("project.audit", {}, [], workspace=ProjectRef(app.db.path, key)).error
    assert app.db.raster(key, 1) == image
