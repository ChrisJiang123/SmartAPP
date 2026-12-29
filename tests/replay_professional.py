"""Optional developer comparison, using the pinned archive and external GIS readers."""

import argparse
import ast
import base64
import hashlib
import io
import os
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from zipfile import ZipFile

import pytest
from sa_spec.models import File, Issue, Json
from sa_tools.registry import execute

from tools.replay_migrated import REVISION

DIGESTS = {
    "tests/test_professional.py": "85cc610f8db6137f542c91cb79c637659f1bea88d39b6fec37ad0d69bb872f0d",
    "smartgis/formats.py": "4c82535da9d739712973aabf66d688fa44ed5d9a59d848c98cee69b8ba25a6c1",
    "smartgis/survey_points.py": "0b5a86cccb248c7139776f50ecd8d66355c474a822021773d70ee1abf4542399",
    "smartgis/raster.py": "21b753ffb618b8cd0a725f27712c1ec7791a6767d672a644619c7aeefdbfbc46",
    "smartgis/vector.py": "b91c65f410fdb701333d5748a0919d9a433d1de755e3a25209aca312ab2c3294",
    "smartgis/plan_templates.py": "277c9bd5811c6bf10e42521eea3560f84775a731506af433237b01f379128683",
}


def settings(key: str) -> Json:
    # The pinned plan_templates examples supply these values. No interactive plan is imported.
    values: dict[str, Json] = {
        "survey": {"epsg": 4547, "datum": "1985 国家高程基准"},
        "vector": {"radius": 300, "source": 4547, "epsg": 4547},
        "raster": {"band": 1, "threshold": 20},
    }
    return values[key]


def check(route: str, params: Json, files: list[File]) -> Json:
    reply = execute(route, params, files)
    if reply.error:
        raise Issue(reply.error)
    if not reply.result or reply.choice:
        raise AssertionError(route)
    return reply.result


def vector_job(files: dict[str, bytes], params: Json) -> tuple[Json, dict[str, bytes]]:
    items = [
        File(name=title + ".geojson", content=files[key].decode("utf8"))
        for key, title in [("sites", "水源"), ("parcels", "地块")]
    ]
    data = check(
        "gis.buffer",
        {**params, "title": "核对", "unit": "m", "side": "all", "export_coverage": True},
        items,
    )
    stats = {"area_m2": data["covered"], "count": data["count"]}
    rows = [[r["id"], r["area"], r["covered"]] for r in data["rows"]]
    return {"statistics": stats, "rows": rows}, {
        "coverage.gpkg": base64.b64decode(data["geopackage"], validate=True)
    }


def raster_job(files: dict[str, bytes], params: Json) -> tuple[Json, dict[str, bytes]]:
    items = [
        File(name=k + ".tif", content=base64.b64encode(files[k]).decode()) for k in ("before", "after")
    ]
    data = check("rs.change", params, items)
    stats = dict(data["stats"], area_m2=data["stats"]["area"])
    with ZipFile(io.BytesIO(base64.b64decode(data["archive"], validate=True))) as z:
        return {"statistics": stats}, {name: z.read(name) for name in z.namelist()}


def survey_job(files: dict[str, bytes], params: Json) -> tuple[Json, dict[str, bytes]]:
    # The generator for these archived rows explicitly sets x=east and y=north.
    points = File(name="测量.csv", xy_order="EN", content=base64.b64encode(files["points"]).decode())
    data = check("survey.fit", params, [points])
    stats = {
        "rmse_xy_m": data["stats"]["checkRmse"],
        "rmse_z_m": data["stats"]["checkHeight"],
        "parameters": dict(data["fit"], dz=data["fit"]["dh"]),
    }
    return {"statistics": stats}, {}


def select(source: str, names: tuple[str, ...]) -> list[str]:
    """Copy just the declared generator definitions. Do not import the old package."""
    found: dict[str, str] = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.FunctionDef) and not node.decorator_list:
            name = node.name
        elif (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            name = node.targets[0].id
        else:
            continue
        if name in names:
            part = ast.get_source_segment(source, node)
            if not part or name in found:
                raise ValueError(name)
            found[name] = part
    if set(found) != set(names):
        raise ValueError(names)
    return [found[key] for key in names]


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for path, digest in DIGESTS.items():
        raw = read(path)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {path}")
        sources[path] = raw.decode("utf8")
    original = sources["tests/test_professional.py"]
    body = original[original.index("def fc(") :]
    # Keep all cases, parametrizations and numeric checks, including the external readers.
    parts = [
        "from __future__ import annotations",
        original[: original.index("from smartgis")],
        """from types import SimpleNamespace
from rasterio.io import DatasetWriter
import shapely as sh
from sa_data.formats import csv_bytes
from sa_spec.models import Issue as Problem
from replay_professional import vector_job, raster_job, survey_job, settings

def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
""",
        *select(sources["smartgis/formats.py"], ("geojson",)),
        "formats=SimpleNamespace(geojson=geojson)",
        *select(sources["smartgis/vector.py"], ("SAMPLE_SITES", "sample")),
        "vector=SimpleNamespace(sample=sample,analyze=vector_job)",
        *select(sources["smartgis/raster.py"], ("encode", "sample")),
        "raster=SimpleNamespace(encode=encode,sample=sample,analyze=raster_job)",
        *select(sources["smartgis/survey_points.py"], ("FIELDS", "sample")),
        "survey=SimpleNamespace(sample=sample,analyze=survey_job)",
        body,
    ]
    return "\n\n".join(parts)


def run(archive: Path) -> int:
    def read(path: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{path}"]
        )

    source = prepare(read)
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    with tempfile.TemporaryDirectory(prefix="smartapp-replay-") as folder:
        script = Path(folder) / "test_professional.py"
        script.write_text(source, encoding="utf8")
        return int(
            pytest.main(["-q", "--noconftest", "-p", "no:cacheprovider", "--tb=short", str(script)])
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
