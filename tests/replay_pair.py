"""Compare archived 3 by 2 Rasterio fixtures and pair functions with the current registry."""

import argparse
import base64
import hashlib
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from replay_professional import select
from sa_spec.models import File, Json
from sa_spec.zh import CHANGE_UNITS as UNITS
from sa_spec.zh import PAIR_DESCRIPTION as LABELS
from sa_tools.registry import execute
from test_zonal import parcels

HASHES = {
    "smartgis/geotiff.py": "414378e970dad52e1a4b98c4ea436590d4f8e47f66f2058e9187c8e349189353",
    "smartgis/pair_grid.py": "62b4f4ad34664b79701fee3be449eb1303ff9e04258358aaec1cbf4661d43153",
    "tests/test_grid_metadata.py": "a6c4622b06a91d40c1746cd8e65abb2eb3b3857ecc8da2573e8fe5daaf6e6547",
}


def common(data: Json) -> Json:
    return {
        "epsg": data["crs"],
        "resolution": data["cellSize"],
        "pixel_area_m2": data["pixelArea"],
        **{k: data[k] for k in ("width", "height", "bounds", "band", "scale", "offset", "unit")},
    }


def compare(
    raw: list[bytes], band: int, grid: Json | None, notes: list[str], with_parcels: bool
) -> None:
    images = [
        File(name=name + ".tif", content=base64.b64encode(b).decode())
        for name, b in zip(("前期", "后期"), raw, strict=True)
    ]
    query: Json = {"band": band}
    inputs = images.copy()
    if with_parcels:
        region = parcels([(0, -4, 4, 0), (4, -4, 12, 0)])
        inputs.insert(1, region)
        query["source"] = 4547
    check = execute("rs.check_pair", query, inputs)
    result = execute("rs.zonal" if with_parcels else "rs.change", query | {"threshold": 10}, inputs)
    if grid is None:
        assert check.error and result.error == check.error and check.notices == result.notices
        assert not check.result and not result.result
        return
    assert not check.error and not result.error
    data = check.result
    assert common(data) == {k: v for k, v in grid.items() if k != "band_metadata"}
    meta = data["bandMetadata"]
    for i, k in enumerate(("before", "after")):
        archived = grid["band_metadata"][k]
        assert meta[k]["descriptionPresent"] == bool(archived["description"])
        assert meta[k]["unit"] == archived["unit"]
        assert data["inputs"][i]["sha256"] == hashlib.sha256(raw[i]).hexdigest()
        assert data["inputs"][i]["bytes"] == len(raw[i])
    assert result.result["bandMetadata"] == meta
    for reply in (check, result):
        assert [v for v in reply.notices if v in (UNITS, LABELS)] == notes
    stats = result.result["stats"]
    assert stats["changed"] == (6 if band == 2 else 0)
    assert stats["area"] == stats["changed"] * 8
    if with_parcels:
        assert data["parcelCount"] == 2
        assert result.result["zonal"]["changed"] == stats["changed"]


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    return "\n\n".join(
        [
            "from __future__ import annotations",
            sources["tests/test_grid_metadata.py"].split("from smartgis")[0],
            """import math
from types import SimpleNamespace
from contextlib import ExitStack
from replay_pair import compare, LABELS, UNITS

class Problem(ValueError):
    pass

class Labels:
    PAIR_DESCRIPTION=LABELS
    PAIR_MISSING_UNIT=UNITS
    def __getattr__(self,key):
        return key

zh_cn=Labels()

# These are the two fixed input locations of the thermal fixture. No old CRS planner.
def check_grid(epsg,west_e,east_e):
    assert epsg==4547 and west_e in (500000,500002) and east_e==west_e+12
projected_crs=SimpleNamespace(check_grid=check_grid)
""",
            *select(sources["tests/test_grid_metadata.py"], ("image",)),
            *select(
                sources["smartgis/geotiff.py"],
                ("pixel_area", "check_dimensions", "display_text", "band_info"),
            ),
            "geotiff=SimpleNamespace(pixel_area=pixel_area,band_info=band_info,display_text=display_text)",
            *select(
                sources["smartgis/pair_grid.py"],
                (
                    "_grid_info",
                    "_calibration_diff",
                    "georeference",
                    "band_notes",
                    "_metadata",
                    "describe",
                ),
            ),
            """
def reference(raw,band,parcels):
    with ExitStack() as stack:
        datasets=[stack.enter_context(stack.enter_context(MemoryFile(b)).open()) for b in raw]
        try:
            grid=describe(*datasets,band)
        except Problem:
            grid=None
        notes=list(band_notes(*datasets,band)) if grid else []
    assert all(d.closed for d in datasets)
    compare(raw,band,grid,notes,parcels)

@pytest.mark.parametrize("parcels",[True,False])
@pytest.mark.parametrize("band",[1,2,0,-1,True,3])
def test_layers(parcels,band):
    reference([image(90),image(110)],band,parcels)

@pytest.mark.parametrize("parcels",[True,False])
@pytest.mark.parametrize("index",[0,1])
@pytest.mark.parametrize("changes",[dict(unit="m"),dict(scale=0.25),dict(offset=4),dict(west=500002),
    dict(description="Other"),dict(other_unit="C"),dict(unit="K "),dict(unit=None)])
def test_changed_header(parcels,index,changes):
    raw=[image(v,**(changes if i==index else {})) for i,v in enumerate([90,110])]
    reference(raw,2,parcels)

@pytest.mark.parametrize("parcels",[True,False])
def test_missing_units(parcels):
    reference([image(90,unit=None),image(110,unit=None,description="Other")],2,parcels)
""",
        ]
    )


def run(archive: Path) -> int:
    return run_tests(archive, prepare)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
