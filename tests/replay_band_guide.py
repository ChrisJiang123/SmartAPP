"""Replay order, statistics and spectral evidence from synthetic archive B scenes."""

import argparse
import ast
import base64
import hashlib
import os
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

import pytest
from replay_index import Problem
from sa_spec.models import File, Json
from sa_tools.registry import execute

from tools.replay_migrated import REVISION

PATH = "tests/test_band_guide.py"
DIGEST = "c69825d6637d27f502c07b43c0a5d2279435a36b7c9c769e9f94c4d88683d8fb"


@dataclass(frozen=True)
class BandGuide:
    file: str
    named_pair: bool = False


def guide_ndvi(request: BandGuide) -> Json:
    file = File(name="波段核对.tif", content=request.file)
    reply = execute("rs.bands", {"named_pair": request.named_pair}, [file])
    if reply.error:
        raise Problem(reply.error)
    data = reply.result
    return {
        "bands": [{**b, "label": " ".join([*b["names"], b["centerUm"] or ""])} for b in data["layers"]],
        "sha256": data["sha256"],
        "suggested": data["selected"],
        "reason": data["reason"],
    }


def guide(raw: bytes, *, named_pair: bool = False) -> Json:
    return guide_ndvi(BandGuide(file=base64.b64encode(raw).decode(), named_pair=named_pair))


def prepare(raw: bytes) -> str:
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError(f"归档摘要不符 {PATH}")
    source = raw.decode("utf8")
    lines = source.splitlines(keepends=True)
    fragments = [
        "from __future__ import annotations",
        source[: source.index("from smartgis")],
        """import hashlib
import replay_band_guide as band_guide
import replay_index as ndvi
from replay_band_guide import BandGuide, guide_ndvi
from sa_data import bands as geotiff

def digest(raw):
    return hashlib.sha256(raw).hexdigest()
""",
        source[source.index("Tags = Mapping") : source.index("@pytest.mark.parametrize")],
    ]
    names = {
        "test_actual_band_order_and_derived_value",
        "test_spectral_names",
        "test_ambiguous_missing_and_conflicting_labels_never_guess",
        "test_unlabeled_statistics_exclude_nodata_mask_and_nonfinite_in_uneven_windows",
        "test_RS_F02_no_inference_without_supported_platform",
        "test_RS_F02_duplicate_wavelength_and_absent_metadata_never_guess",
        "test_RS_F02_do_not_hide_conflicting_evidence",
    }
    # Only the guide sections of these two functions precede the retired Store.
    sections = {
        "test_RS_F02_s2a_wavelength_order_and_evidence": "    store = Store(",
        "test_RS_F02_bad_or_conflicting_wavelength_requires_review": "    req = run_request(",
    }
    for node in ast.parse(source).body:
        if not isinstance(node, ast.FunctionDef) or node.name not in names | sections.keys():
            continue
        start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
        chunk = "".join(lines[start - 1 : node.end_lineno])
        if node.name in sections:
            chunk = chunk[: chunk.index(sections[node.name])]
        # Patch the actual raster iterator used by rs.bands.
        fragments.append(
            chunk.replace('patch.setattr(geotiff, "read_band",', 'patch.setattr(geotiff, "samples",')
        )
    return "\n\n".join(fragments)


def run(archive: Path) -> int:
    def read(path: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{path}"]
        )

    source = prepare(read(PATH))
    os.environ["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    with tempfile.TemporaryDirectory(prefix="smartapp-band_guide-") as folder:
        script = Path(folder) / "test_archive_band_guide.py"
        script.write_text(source, encoding="utf8")
        return int(
            pytest.main(["-q", "--noconftest", "-p", "no:cacheprovider", "--tb=short", str(script)])
        )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
