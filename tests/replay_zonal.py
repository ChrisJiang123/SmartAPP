"""Run complete archived parcel assertions against the current zonal command and ledger."""

import argparse
import hashlib
from collections import Counter
from collections.abc import Callable
from pathlib import Path

from replay_change import ParcelLayer
from replay_change import analyze as change
from replay_change import run as run_tests
from replay_professional import DIGESTS, select
from sa_spec.models import Json

HASHES = {
    "tests/test_zonal.py": "d20f65b9e514350d1fe36ead0b5e1c296f02fe579984d59358363955a6d3a47b",
    "smartgis/formats.py": DIGESTS["smartgis/formats.py"],
    "smartgis/raster.py": DIGESTS["smartgis/raster.py"],
}

FIELDS = {
    "id": "parcel_id",
    "area": "changed_area_m2",
    "changedPercent": "changed_percent",
    "shared": "shared_center_pixels",
    "validPercent": "valid_pixel_percent",
    "beforeInvalid": "before_only_invalid",
    "afterInvalid": "after_only_invalid",
    "bothInvalid": "both_invalid",
    "status": "coverage_status",
    "extent": "grid_extent",
    "parcelArea": "parcel_area_m2",
    "gridArea": "in_grid_area_m2",
    "gridPercent": "grid_coverage_percent",
}


def ledger(row: Json) -> Json:
    return {FIELDS.get(key, key): value for key, value in row.items()}


def analyze(
    files: dict[str, bytes], params: Json, *, parcels: ParcelLayer
) -> tuple[Json, dict[str, bytes]]:
    result, outputs = change(files, params, parcels=parcels)
    zones = result.pop("zone_records")
    counts = Counter(r["status"] for r in zones["rows"])
    result["statistics"]["zonal"] = {
        "inside": ledger(zones["inside"]),
        "outside": ledger(zones["outside"]),
        "parcels": [ledger(row) for row in zones["rows"]],
        "shared_center_pixels": zones["shared"],
        "partial_grid_parcels": zones["partial"],
        "coverage": [{"code": code, "count": count} for code, count in counts.items()],
    }
    # The separate full ledger is the file with the outside row and six validity classes.
    outputs["zonal.csv"] = outputs["zonal_balance.csv"]
    return result, outputs


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    original = sources["tests/test_zonal.py"]
    # Preserve entire test functions and their parameter lists, including the 2000-parcel fixture.
    return "\n\n".join(
        [
            "from __future__ import annotations",
            original[: original.index("from smartgis")],
            """from types import SimpleNamespace
from replay_zonal import analyze, ParcelLayer
from replay_change import Problem
from rasterio.io import DatasetWriter
zh_cn=SimpleNamespace(INPUT_RASTER_WRITE="无法生成测试栅格")

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
""",
            *select(sources["smartgis/formats.py"], ("geojson",)),
            *select(sources["smartgis/raster.py"], ("encode", "sample")),
            "raster=SimpleNamespace(analyze=analyze,encode=encode,sample=sample)",
            original[original.index("GRID =") : original.index("def test_global_validity")],
            original[original.index("def test_diagonal") : original.index("def test_invalid_interior")],
            original[
                original.index('@pytest.mark.parametrize(\n    "shape,area,covered"') : original.index(
                    "def test_partial_coverage"
                )
            ],
        ]
    )


def run(archive: Path) -> int:
    return run_tests(archive, prepare)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
