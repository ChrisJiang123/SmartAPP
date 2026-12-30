"""Check the archived GeoPackage directory cases against the registered catalog command."""

import argparse
import base64
import hashlib
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from replay_professional import DIGESTS, select
from sa_spec.models import File, Json
from sa_tools.registry import execute

HASHES = {
    "tests/test_geopackage.py": "607b7f1c82dfd4655758bef76a6456c17bdecd78080fe8378d603a4876cd2834",
    "smartgis/formats.py": DIGESTS["smartgis/formats.py"],
    "smartgis/vector.py": DIGESTS["smartgis/vector.py"],
}


class Problem(ValueError):
    pass


def inspect(raw: bytes, source: int) -> Json:
    file = File(name="目录.gpkg", content=base64.b64encode(raw).decode())
    reply = execute("data.gpkg_catalog", {"source": source}, [file])
    assert base64.b64decode(file.content) == raw
    if reply.error:
        assert reply.error == "gpkg_input" and reply.notices and not reply.result
        raise Problem(reply.notices[0])
    assert reply.outcome == "unchanged" and not reply.choice
    return dict(reply.result["catalog"])


class Disallowed(ValueError):
    pass


def selected(raw: bytes, layer: str, field: str, sites: bytes) -> list[Json]:
    parcels = File(
        name="地块.gpkg", content=base64.b64encode(raw).decode(), gpkg_layer=layer, gpkg_id=field
    )
    points = File(name="水源.geojson", content=sites.decode("utf8"))
    preview = execute("data.parcel_check", {"source": 4547}, [parcels])
    report = execute(
        "gis.buffer",
        {"source": 4547, "epsg": 4547, "radius": 300, "unit": "m", "side": "all", "title": "核对"},
        [points, parcels],
    )
    assert base64.b64decode(parcels.content) == raw
    assert preview.error == report.error and not preview.choice and not report.choice, (
        preview.error,
        report.error,
    )
    if preview.error:
        assert not preview.result and not report.result
        assert preview.notices and preview.notices == report.notices
        raise Disallowed(" ".join(preview.notices))
    rows = list(report.result["rows"])
    assert preview.result["layers"][0]["count"] == len(rows)
    return rows


def area_reference(raw: bytes) -> str:
    if (
        hashlib.sha256(raw).hexdigest()
        != "ec3b6b58906fe04b72557cd722d247033ce76f6154343b24a3db4c6c0a324e7d"
    ):
        raise ValueError("归档分区算法摘要不符")
    source = raw.decode("utf8")
    return (
        source[: source.index("from . import")]
        + "\nzh_cn=SimpleNamespace(BUFFER_INPUT='input',BUFFER_BALANCE='balance',BUFFER_REMAINDER='remaining')\n"
        + source[source.index("class ParcelPart(") :]
    )


def selection_cases(raw: bytes) -> str:
    if (
        hashlib.sha256(raw).hexdigest()
        != "dfa11175e2f78be1dacd1b5054bf69b2800ed723165fd97c6ded41e8ed28396b"
    ):
        raise ValueError("图层选择用例摘要不符")
    source = raw.decode("utf8")
    # Keep the fixtures and both full parameter lists, including the prior
    # vertex limit. The current reader budgets memory instead of limiting rows.
    return "\n\n".join(
        [
            "from replay_geopackage import selected,Disallowed",
            source[source.index("LAYER = ") : source.index("def request(")],
            source[
                source.index("@pytest.mark.parametrize(") : source.index(
                    "def test_selection_revalidated"
                )
            ],
            """def test_selection(raw,layer,field,reason):
    with pytest.raises(Disallowed) as exc:
        selected(raw,layer,field,sample()["sites"])
    message=str(exc.value)
    if reason=="编号重复":
        assert all(word in message for word in ("主键","重复","第 2 行","第 1 行","相同"))
    else:
        assert reason in message
""",
            source[
                source.index("def replace_geometry(") : source.index("def test_actual_geometry_checked")
            ],
            # Keep the decorator adjacent to its test function.
            SELECTION,
        ]
    )


SELECTION = """
def test_payload(raw,change,reason):
    changed=replace_geometry(raw,change)
    assert inspect(changed,4547)["candidates"]==2
    def rows(data):
        return selected(data,"子集",KEY,sample()["sites"])
    if reason=="单层顶点":
        # These two geometrically equivalent inputs have different vertex lists.
        # Check every raw value against the archived algorithm on the same vertices.
        sites=[sh.geometry.shape(f["geometry"]) for f in json.loads(sample()["sites"])["features"]]
        shapes={f["id"]:sh.geometry.shape(f["geometry"]) for f in json.loads(sample()["parcels"])["features"][:3]}
        first=next(iter(shapes))
        dense=sh.from_wkb(change(b"")[8:])
        assert dense.equals(shapes[first]) and sh.get_num_coordinates(dense)>100000
        def reference(geometry):
            parcels=shapes|{first:geometry}
            split=partition(sites,parcels,300,export_uncovered=False)
            return [dict(id=p.key,area=p.area,covered=p.covered,remaining=p.remaining,
                        distance=min(parcels[p.key].distance(site) for site in sites)) for p in split.parts]
        assert rows(raw)==reference(shapes[first])
        assert rows(changed)==reference(dense)
        return
    with pytest.raises(Disallowed) as exc:
        rows(changed)
    message=str(exc.value)
    expected={
        "按主键排序.*无效几何.*自相交":("主键","第 1 行","自相交"),
        "无效几何.*面为空":("第 1 行","面为空"),
        "重叠":("主键","第 1 行","第 2 行","重叠"),
        "适用区域":("EPSG:4547","适用范围不符"),
    }.get(reason,(reason,))
    assert all(word in message for word in expected),message
    assert "0.5" not in message

def test_selected_rows(raw):
    layer=next(item for item in inspect(raw,4547)["layers"] if item["name"]==LAYER)
    assert layer["id_fields"]==["fid",KEY,"重复"]
    sites=sample()["sites"]
    baseline,_=vector_job(sample(),dict(source=4547,epsg=4547,radius=300))
    rows=selected(raw,LAYER,KEY,sites)
    assert len(rows)==20
    assert [[r["id"],r["area"],r["covered"]] for r in rows]==baseline["rows"]
    assert selected(raw,LAYER,"fid",sites)[0]["id"]=="1"
    assert len(selected(raw,"子集",KEY,sites))==3

def test_big_endian(raw):
    polygon=sh.box(500000,3320000,500250,3320250)
    blob=bytes([71,80,0,0])+(4547).to_bytes(4,"big")+sh.to_wkb(polygon,byte_order=0)
    changed=replace_geometry(raw,lambda _:blob)
    sites=sample()["sites"]
    assert selected(changed,"子集",KEY,sites)==selected(raw,"子集",KEY,sites)

def test_non_adjacent_overlap(raw):
    changed=replace_geometry(raw,lambda _:binary(sh.box(500001,3320501,500003,3320503)))
    assert inspect(changed,4547)["candidates"]==2
    with pytest.raises(Disallowed) as exc:
        selected(changed,"子集",KEY,sample()["sites"])
    assert all(word in str(exc.value) for word in ("第 1 行","第 3 行","主键","重叠"))
"""


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    original = sources["tests/test_geopackage.py"]
    # The old HTTP server test has no matching endpoint. The five directory
    # checks use the current command for reads and patch the real reader limits.
    cases = original[
        original.index("@pytest.fixture") : original.index("def test_studio_inspection_is_read_only(")
    ]
    return "\n\n".join(
        [
            """from __future__ import annotations
import hashlib
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pyogrio.raw
import pytest
import shapely as sh
from shapely.geometry import box,mapping
from sa_data import geopackage as active_reader
from replay_professional import vector_job
from replay_geopackage import inspect,Problem

geopackage=SimpleNamespace(inspect=inspect)
def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
""",
            *select(sources["smartgis/formats.py"], ("geojson",)),
            "formats=SimpleNamespace(geojson=geojson)",
            *select(sources["smartgis/vector.py"], ("SAMPLE_SITES", "sample")),
            "vector=SimpleNamespace(sample=sample,analyze=vector_job)",
            cases.replace("monkeypatch.setattr(geopackage,", "monkeypatch.setattr(active_reader,"),
            area_reference(read("smartgis/buffer_geometry.py")),
            selection_cases(read("tests/test_parcel_selection.py")),
        ]
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run_tests(cli.parse_args().archive, prepare))
