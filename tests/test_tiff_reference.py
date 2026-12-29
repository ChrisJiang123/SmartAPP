"""Conflict between projected and base CRS must be reported before accepting the grid."""

import base64
import io

import pytest
import tifffile as tif
from sa_tools.registry import execute
from test_ndvi import scene


def labelled(code, base, revision=(1, 1, 1), *, extra=(), dtype="H"):
    doc = scene(code=code)
    tags = [1024, 0, 1, 1, 1025, 0, 1, 1, 2048, 0, 1, base, 3072, 0, 1, code, *extra]
    data = io.BytesIO(base64.b64decode(doc.content))
    with tif.TiffFile(data, mode="r+") as dataset:
        dataset.pages[0].tags[34735].overwrite((*revision, len(tags) // 4, *tags), dtype=dtype)
    return doc.model_copy(update={"content": base64.b64encode(data.getvalue()).decode()})


@pytest.mark.parametrize("revision", [(1, 1, 0), (1, 1, 1)])
@pytest.mark.parametrize("code,base", [(4547, 4490), (32650, 4326), (32750, 4326)])
def test_K02_02_K18_03_confirm_geographic_declaration(code, base, revision):
    file = labelled(code, base, revision)
    result = execute("rs.ndvi", {}, [file])
    assert not result.error and result.result["crs"] == code
    assert result.result["stats"]["mean"] == 0.125


@pytest.mark.parametrize("code,base", [(4547, 4326), (32650, 4490), (32750, 4490), (4547, 32767)])
def test_K02_02_K18_03_refuse_unverified_or_conflicting_base(code, base):
    file = labelled(code, base)
    old = file.content
    result = execute("rs.ndvi", {}, [file])
    assert result.error == "grid" and not result.result
    notice = result.notices[0]
    assert str(code) in notice and str(base) in notice and "基准" in notice
    for action in ("data.summary", "data.check"):
        layer = execute(action, {}, [file]).result["layers"][0]
        assert layer["detail"] == notice and "crs" not in layer
    for action, args in [("rs.check_pair", {"band": 1}), ("rs.change", {"band": 1, "threshold": 1})]:
        pair = execute(action, args, [scene(code=code), file])
        assert pair.error == "grid" and not pair.result
        assert pair.notices[0].startswith("后期") and notice in pair.notices[0]
    assert file.content == old


@pytest.mark.parametrize(
    "options",
    [
        {"revision": (0, 1, 1)},
        {"revision": (1, 2, 0)},
        {"revision": (1, 1, 2)},
        {"dtype": "I"},
        {"extra": (2048, 0, 1, 4490)},
        {"extra": (2048, 0, 1, 4326)},
        {"extra": (3072, 0, 1, 4547)},
        {"extra": (3076, 0, 2, 9001)},
    ],
)
def test_K01_03_K18_03_geokey_directory_cannot_be_guessed(options):
    item = labelled(4547, 4490, **options)
    result = execute("rs.ndvi", {}, [item])
    assert result.error == "grid" and "标签" in result.notices[0]
