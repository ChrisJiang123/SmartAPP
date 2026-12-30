"""Compare the two archived contact lists and 14 malformed features with current commands."""

import argparse
import ast
import hashlib
import json
import runpy
import subprocess
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

from replay_professional import DIGESTS, select
from sa_spec.models import Json
from sa_tools.registry import execute
from shapely.geometry import shape
from test_gis import Q, files
from test_parcel_contact import touching

from tools.replay_migrated import REVISION

HASHES = {
    "tests/test_vector_inspection.py": "d62c209c74a0cc447c43967a9703322688e084b31915cd78ff8886790beb16ac",
    "smartgis/vector.py": DIGESTS["smartgis/vector.py"],
    "smartgis/parcel_geometry.py": "dcf86397b62747acb1ef951ed966626d7ae60030c36b05588258a20c6b06b407",
}
Bounds = tuple[float, float, float, float]


def contact(bounds: Bounds, old_overlap: bool) -> Json:
    site, doc = touching(bounds)
    shapes = [shape(row["geometry"]) for row in json.loads(doc.content)["features"]]
    area = shapes[0].intersection(shapes[1]).area
    preview = execute("data.parcel_check", {}, [doc])
    direct = execute("gis.buffer", Q, [site, doc])
    assert preview.error == direct.error and preview.error in (None, "overlap")
    if preview.error:
        assert preview.notices == direct.notices and not direct.result
    else:
        assert preview.result["layers"][0]["count"] == direct.result["count"] == 2
    return {
        "archived": "overlap" if old_overlap else "accepted",
        "current": preview.error or "accepted",
        "area_m2": area,
        "matches": old_overlap == bool(preview.error),
    }


def contacts(cases: Sequence[tuple[Bounds, bool]]) -> list[Json]:
    rows = [contact(*case) for case in cases]
    different = [i for i, row in enumerate(rows) if not row["matches"]]
    # Question 7 is unresolved. Never turn an extra or moved difference into a pass.
    assert len(rows) == 7 and different == [2], rows
    assert cases[2] == ((10 - 5e-10, 0, 20, 10), False)
    return rows


REASONS = {
    "空几何": ("为空", "空几何"),
    "第 1 个内环为空": ("第 1 个内环为空",),
    "顶点不足": ("至少需要 4 个位置",),
    "外环未闭合": ("外环没有闭合",),
    "第 2 个顶点维度不符": ("第 2 个位置坐标维度不符",),
    "坐标不是数值": ("坐标不是数值",),
    "超出数值范围": ("超出可读取的数值范围",),
    "无效几何.*自相交": ("自相交",),
    "内环位于外环之外": ("内环位于外环外部",),
    "第 2 个面为空": ("第 2 部分的面为空",),
    "第 2 个面外环未闭合": ("第 2 部分的外环没有闭合",),
}


def invalid(geometry: object, reason: str) -> None:
    site, doc = files()
    data = json.loads(doc.content)
    data["features"][1].update(id="PRIVATE-PARCEL", geometry=geometry)
    doc.content = json.dumps(data)
    inspected = execute("data.parcel_check", {}, [doc])
    measured = execute("gis.buffer", Q, [site, doc])
    assert inspected.error == measured.error and not inspected.result and not measured.result
    assert inspected.notices == measured.notices
    if reason == "非有限":
        # The fixture contains a NaN token. Current strict JSON parsing rejects
        # the document earlier, so a feature position is not available.
        assert inspected.error == "json" and "NaN" in doc.content
        return
    assert inspected.error == "geometry"
    (message,) = inspected.notices
    assert "第 2 个要素" in message and any(s in message for s in REASONS[reason]), message
    for term in ("PRIVATE-PARCEL", "500010", "3320010", "Self-intersection"):
        assert term not in message


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    test = sources["tests/test_vector_inspection.py"]
    groups = {
        "test_contact_is_allowed_in_both_buffer_checks": "allowed",
        "test_overlap_blocks_preflight_and_direct_run_with_the_same_pair": "blocked",
        "test_parcel_geometry_localizes_source_without_disclosing_values": "malformed",
    }
    pieces = [
        """from __future__ import annotations
import math
import shapely as sh
from types import SimpleNamespace
zh_cn=SimpleNamespace(PARCEL_GEOM_OVERLAP="overlap",PARCEL_GEOM_INTERSECTION_UNKNOWN="unknown")
def _issue(low,message,**kwargs):
    return ValueError(message)
""",
        *select(sources["smartgis/parcel_geometry.py"], ("check_overlap",)),
        *select(sources["smartgis/vector.py"], ("OVERLAP_TOLERANCE_M2",)),
        *select(test, ("_polygon", "SQUARE", "CROSSING")),
    ]
    for node in ast.parse(test).body:
        if isinstance(node, ast.FunctionDef) and node.name in groups:
            (decorator,) = node.decorator_list
            assert isinstance(decorator, ast.Call)
            values = ast.get_source_segment(test, decorator.args[1])
            assert values
            pieces.append(groups.pop(node.name) + "=" + values)
    assert not groups
    return "\n\n".join(pieces)


def compare(archive: Path) -> list[Json]:
    def read(path: str) -> bytes:
        return subprocess.check_output(
            ["git", "--no-replace-objects", "-C", str(archive), "cat-file", "blob", f"{REVISION}:{path}"]
        )

    source = prepare(read)
    with tempfile.TemporaryDirectory(prefix="smartapp-boundaries-") as folder:
        script = Path(folder) / "reference.py"
        script.write_text(source, encoding="utf8")
        reference = runpy.run_path(str(script))
    assert len(reference["malformed"]) == 14
    for geometry, reason in reference["malformed"]:
        invalid(geometry, reason)
    rows = []
    for group, expected in (("allowed", False), ("blocked", True)):
        for bounds in reference[group]:
            _, doc = touching(bounds)
            first, second = [shape(row["geometry"]) for row in json.loads(doc.content)["features"]]
            try:
                reference["check_overlap"](
                    first, second, 1, 2, area_tolerance=reference["OVERLAP_TOLERANCE_M2"], package=False
                )
            except ValueError as exc:
                assert str(exc) == "overlap"
                refused = True
            else:
                refused = False
            assert refused == expected
            rows.append((bounds, refused))
    return contacts(rows)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    cli.add_argument("--require-contact-parity", action="store_true")
    args = cli.parse_args()
    result = compare(args.archive)
    differences = [row for row in result if not row["matches"]]
    print(
        json.dumps(
            {
                "contactCases": len(result),
                "differences": differences,
                "review": "docs/questions.md",
                "question": 7,
            }
        )
    )
    raise SystemExit(int(args.require_contact_parity and bool(differences)))
