"""Read NDVI output with the pinned archive's independent Rasterio checks."""

import argparse
import base64
import hashlib
import io
import os
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from xml.etree import ElementTree as ET

import pytest
import tifffile
from replay_professional import select
from sa_spec import zh
from sa_spec.models import File, Json
from sa_tools.registry import execute

from tools.replay_migrated import REVISION

HASHES = {
    "tests/test_ndvi.py": "a16b92a63d29bdcb44105124c4bfd704d1d5808c4ed1e198b7d82d97781d5513",
    "tests/test_ndvi_contract.py": "ae300a9feac1a5d8148b6cc07e4e330836132099b67901242a26e249f3334997",
}


class Problem(ValueError):
    """Only an explicit command refusal may satisfy a test expecting a rejection."""


def calculate(raw: bytes, *, red_band: int, nir_band: int) -> tuple[Json, bytes]:
    image = File(name="核对.tif", content=base64.b64encode(raw).decode())
    reply = execute("rs.ndvi", {"red_band": red_band, "nir_band": nir_band}, [image])
    if reply.error:
        raise Problem(reply.notices[0] if reply.notices else zh.ERRORS[reply.error])
    data = reply.result
    assert not reply.choice and data.get("geotiff")
    output = base64.b64decode(data["geotiff"], validate=True)
    with tifffile.TiffFile(io.BytesIO(output)) as tif:
        metadata = ET.fromstring(tif.pages[0].tags[42112].value)
    stats = data["stats"]
    channels = {
        key: {k: data["calibration"][key][k] for k in ("band", "scale", "offset", "unit")}
        for key in ("red", "nir")
    }
    return {
        **stats,
        **channels,
        "method": metadata.findtext("./Item[@name='method']"),
        "nodata": data["validity"]["nodata"],
        "pixel_area": data["pixelArea"],
        "outside_range": stats["outside"],
        "invalid": {
            "red_only": stats["redInvalid"],
            "nir_only": stats["nirInvalid"],
            "both": stats["bothInvalid"],
            "zero_denominator": stats["zero"],
            "unstable_denominator": stats["unstable"],
        },
    }, output


def analyze(files: dict[str, bytes], params: Json) -> tuple[Json, bytes]:
    return calculate(files["image"], **params)


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    original = sources["tests/test_ndvi.py"]
    contract = sources["tests/test_ndvi_contract.py"]
    return "\n\n".join(
        [
            "from __future__ import annotations",
            original[: original.index("from smartgis")],
            """from fractions import Fraction
from types import SimpleNamespace
from replay_index import Problem, analyze, calculate
ndvi = SimpleNamespace(calculate=calculate, analyze=analyze)

def canonical(value):
    return json.dumps(value,sort_keys=True,allow_nan=False).encode()
""",
            original[original.index("GRID = from_origin") : original.index("def test_ndvi_not_routed")],
            *select(contract, ("cancellation",)),
            # The first contract also exercises the retired Store API. Keep the complete
            # numerical section here and verify SmartApp persistence via its own API.
            contract[contract.index("@pytest.mark.parametrize") : contract.index("    store = Store(")],
            contract[contract.index("def test_RS_F16_separate_offsets") :],
        ]
    )


def run(archive: Path) -> int:
    def read(path: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{path}"]
        )

    source = prepare(read)
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    with tempfile.TemporaryDirectory(prefix="smartapp-index-") as folder:
        script = Path(folder) / "test_archive_index.py"
        script.write_text(source, encoding="utf8")
        return int(
            pytest.main(["-q", "--noconftest", "-p", "no:cacheprovider", "--tb=short", str(script)])
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
