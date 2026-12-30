"""Run the pinned identifier expression and validator against buffer and zonal inputs."""

import argparse
import ast
import hashlib
import json
from collections.abc import Callable
from pathlib import Path

from replay_change import run
from replay_point_table import HASHES as POINT_HASHES
from replay_professional import DIGESTS
from sa_spec.models import Json
from sa_tools.registry import execute
from test_change import pair
from test_gis import Q, files
from test_zonal import PARAMS, parcels

VECTOR = "smartgis/vector.py"
IDS = "smartgis/parcel_ids.py"
FORMATS = "core/sg_data/formats.py"
HASHES = {
    VECTOR: DIGESTS[VECTOR],
    IDS: "219f81f6e02d3fa39cf850e698c5eec90b4fd812a9f55b2ced98e129a811e955",
    FORMATS: POINT_HASHES[FORMATS],
}


def pinned(name: str, raw: bytes) -> str:
    if hashlib.sha256(raw).hexdigest() != HASHES[name]:
        raise ValueError(f"归档摘要不符 {name}")
    return raw.decode("utf-8-sig")


def expression(source: str) -> str:
    candidates = [
        ast.unparse(node.value)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Assign)
        and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "key"
        and isinstance(node.value, ast.Call)
        and ast.unparse(node.value.func) == "item.get"
        and "parcel_ids.MISSING" in ast.unparse(node.value)
    ]
    if len(candidates) != 1:
        raise ValueError("未能定位原编号读取规则")
    return candidates[0]


def current(fields: Json, zonal: bool) -> str | None:
    point, layer = files()
    if zonal:
        layer = parcels([(0, -20, 40, 0)])
    doc = json.loads(layer.content)
    feature = doc["features"][0]
    feature.pop("id", None)
    feature["properties"] = {}
    feature.update(fields)
    doc["features"] = [feature]
    layer.content = json.dumps(doc)
    original = layer.content
    reply = (
        execute("rs.zonal", PARAMS, [*pair(), layer])
        if zonal
        else execute("gis.buffer", Q, [point, layer])
    )
    assert layer.content == original and not reply.choice
    if reply.error:
        assert not reply.result
        assert reply.error == ("zonal_id" if zonal and not fields else "feature_id")
        return None
    result = reply.result["zonal"] if zonal else reply.result
    (row,) = result["rows"]
    return str(row["id"])


def classify(label: str, zonal: bool, archived: str | None, observed: str | None) -> str:
    if label in {"编号", "name"}:
        assert archived == (None if zonal else "1") and observed == "A"
        return "different"
    assert archived == observed, (label, zonal, archived, observed)
    return "same"


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {name: pinned(name, read(name)) for name in HASHES}
    ids = sources[IDS]
    formats = sources[FORMATS]
    selector = expression(sources[VECTOR])
    return "\n\n".join(
        [
            "from __future__ import annotations",
            """from types import SimpleNamespace
import pytest
from replay_parcel_identifiers import current, classify
class Problem(ValueError):
    pass
class Clarification(Problem):
    def __init__(self,message,*,issues):
        assert issues[0]["position"]==1
        super().__init__(message)
class Labels:
    def __getattr__(self,key):
        return key
zh_cn=Labels()
""",
            formats[
                formats.index("class IdentifierTypeError(") : formats.index("class InvalidGeoJSON(")
            ],
            """validate_id=check_id
def check_id(value):
    try:
        return validate_id(value)
    except (IdentifierTypeError,InvalidIdentifier) as exc:
        raise Problem from exc
""",
            ids[ids.index("MISSING =") : ids.index("def default_notice(")],
            ids[ids.index("class ParcelIds:") :],
            f"""parcel_ids=SimpleNamespace(MISSING=MISSING)
def archived(item,zonal):
    selected={selector}
    try:
        return ParcelIds(package=False,required=zonal).add(selected,1)
    except Clarification:
        return None
""",
            CASES,
        ]
    )


CASES = """
GROUPS={
    "missing":{},
    "id":{"id":"A","properties":{"id":"B","编号":"C","name":"D"}},
    "property":{"properties":{"id":"A","编号":"C","name":"D"}},
    "编号":{"properties":{"编号":"A","name":"B"}},
    "name":{"properties":{"name":"A"}},
    "null":{"id":None,"properties":{"id":"A"}},
    "empty":{"properties":{"id":"","name":"A"}},
    "spaced":{"id":" 空白 "},
    "bool":{"id":True},
    "zero":{"id":0},
    "chinese":{"id":"测区甲-01"},
    "leading":{"properties":{"id":"001"}},
}
@pytest.mark.parametrize("zonal",[False,True])
@pytest.mark.parametrize("field",list(GROUPS))
def test_identifier(field,zonal):
    item=GROUPS[field]
    status=classify(field,zonal,archived(item,zonal),current(item,zonal))
    assert (status=="different")== (field in ("编号","name"))
"""


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive, prepare))
