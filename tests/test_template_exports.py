"""Check archived template requirements against actual command descriptions and export bytes."""

import io
from zipfile import ZipFile

import pytest
import replay_template_exports as replay


def test_K18_03_require_pinned_template_before_parsing():
    with pytest.raises(ValueError, match="摘要"):
        replay.templates(b"not a template")


@pytest.mark.parametrize("key", ["vector", "raster", "survey", "raster_ndvi", "raster_zonal"])
def test_K18_02_K18_03_registered_inputs_and_real_outputs(tmp_path, key):
    content = replay.export(tmp_path, key)
    with ZipFile(io.BytesIO(content)) as archive:
        items = archive.namelist()
    extras = ("zonal_balance.csv",) if key == "raster_zonal" else ()
    expected = tuple(name for name in items if name not in extras)
    assert len(expected) >= 2
    replay.check_files(content, expected, extras)
    for damaged in [expected[:-1], (*expected, "missing.csv"), (*expected, expected[0])]:
        with pytest.raises(AssertionError):
            replay.check_files(content, damaged, extras)


@pytest.mark.parametrize("role", ["before", "after"])
def test_K18_02_K18_03_do_not_collapse_ordered_roles(role):
    replay.check_inputs("raster", ["before", "after"], ["band", "threshold"])
    with pytest.raises(AssertionError):
        replay.check_inputs("raster", [role, role], ["band", "threshold"])
    with pytest.raises(AssertionError):
        replay.check_inputs("raster", ["after", "before"], ["band", "threshold"])
    with pytest.raises(AssertionError):
        replay.check_inputs("raster", ["before", "after"], ["band", "threshold", "unknown"])
