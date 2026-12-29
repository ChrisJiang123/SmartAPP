"""Archive B raster extents and registered CGCS2000 grid origins."""

import base64
import io
import math
from types import SimpleNamespace

import pytest
import tifffile as tif
from pyproj import CRS
from sa_crs import plane
from sa_spec.models import Issue
from sa_tools.registry import execute
from test_ndvi import scene


def scaled(dx, dy):
    file = scene()
    buffer = io.BytesIO(base64.b64decode(file.content))
    with tif.TiffFile(buffer, mode="r+") as dataset:
        dataset.pages[0].tags[33550].overwrite((dx, dy, 0.0))
    return file.model_copy(update={"content": base64.b64encode(buffer.getvalue()).decode()})


@pytest.mark.parametrize(("dx", "dy"), [(1e-12, 500), (500, 1e-12)])
def test_K18_03_K01_03_grid_collapse_rejected_before_computation(dx, dy):
    item = scaled(dx, dy)
    assert execute("data.check", {}, [item]).result["issues"] == ["grid"]
    assert execute("rs.check_pair", {"band": 1}, [item, item]).error == "grid"
    assert execute("rs.ndvi", {}, [item]).error == "grid"
    assert execute("rs.change", {"band": 1, "threshold": 5}, [item, item]).error == "grid"


def test_K18_03_K02_02_registered_origin_both_strip_families():
    for code in range(4491, 4555):
        crs = CRS.from_epsg(code)
        vals = {p.code: p.value for p in crs.coordinate_operation.params}
        shift = vals["8806"]
        assert shift % 1_000_000 == 500_000
        assert plane.expected_prefix(code) == int(shift // 1_000_000)
        low = shift - 500_000
        high = shift + 500_000
        plane.check_grid_range(crs, code, low, math.nextafter(high, -math.inf))
        for west, east in [
            (math.nextafter(low, -math.inf), shift),
            (shift, high),
            (high, high + 1),
            (shift, shift),
            (shift, shift - 1),
            (float("nan"), shift),
            (low, math.inf),
        ]:
            with pytest.raises(Issue):
                plane.check_grid_range(crs, code, west, east)


@pytest.mark.parametrize(
    ("lon", "false_east"), [(117, 500000), (114, 38500000), (114, None), (None, 500000)]
)
def test_K18_03_inconsistent_definition_cannot_authorize_grid(monkeypatch, lon, false_east):
    class CRSStub:
        coordinate_operation = SimpleNamespace(
            params=[
                SimpleNamespace(code=key, value=value)
                for key, value in [("8802", lon), ("8806", false_east)]
                if value is not None
            ]
        )

    with pytest.raises(Issue):
        plane.check_grid_range(CRSStub(), 4547, 500000, 500100)
