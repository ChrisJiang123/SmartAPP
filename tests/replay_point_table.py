"""Replay the archived point and text readers alongside the current data.check command."""

import argparse
import base64
import hashlib
from collections.abc import Callable
from pathlib import Path

from replay_change import run as run_tests
from sa_spec.models import File, Json, Reply
from sa_tools.registry import execute

HASHES = {
    "smartgis/csv_reading.py": "0756bee0c8f5c1e4e47be191b4ac1e382c3f38e236583b3d2f378d60852a95a6",
    "smartgis/site_columns.py": "fd89408be205d5bddb8b8211f1cd28eb887c75a4834e0d4531ba7e51ddd2328a",
    "core/sg_data/formats.py": "e4db232fc8ea10cea5ce47de1c3207b0c0d15318f5a680ee915902491559bd5f",
}


def observed(reply: Reply) -> Json:
    assert not reply.error and not reply.choice
    (layer,) = reply.result["layers"]
    (record,) = reply.result["pointReadings"]
    (digest,) = reply.result["pointDigests"]
    return {
        "bounds": layer["bounds"],
        "count": record["count"],
        "ignored": record["ignored"],
        **{k: digest[k] for k in ("utf8Bytes", "utf8Sha256", "normalizedBytes", "normalizedSha256")},
    }


def check(reply: Reply, expected: Json) -> None:
    assert observed(reply) == expected


def compare(raw: bytes, codec: str, reference: Json) -> None:
    file = File(
        name="位置.csv",
        content=base64.b64encode(raw).decode(),
        codec=None if codec == "utf-8-sig" else codec,
        source_epsg=4547,
        site_key="点,号",
        site_east="东",
        site_north="北",
    )
    result = execute("data.check", {}, [file])
    if "rows" in reference:
        assert result.error == "csv_rows" and not result.result
        report = execute("data.summary", {}, [file]).result["layers"][0]["rowReport"]
        assert report["total"] == reference["total"]
        for detail, old in zip(report["examples"], reference["rows"], strict=True):
            assert detail.startswith(f"第 {old['line']} 行")
            assert f"第 {old['columns'][0]} 列" in detail
        assert "私有" not in str(report)
    else:
        check(result, reference)
        assert result.result["pointReadings"][0]["sha256"] == hashlib.sha256(raw).hexdigest()


def prepare(read: Callable[[str], bytes]) -> str:
    sources = {}
    for name, digest in HASHES.items():
        raw = read(name)
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"归档摘要不符 {name}")
        sources[name] = raw.decode("utf8")
    codec = sources["smartgis/csv_reading.py"]
    table = sources["smartgis/site_columns.py"]
    formats = sources["core/sg_data/formats.py"]
    # Keep only the pinned CSV algorithms and ID validator. Message strings do
    # not participate in the comparison of line numbers and physical columns.
    return "\n\n".join(
        [
            "from __future__ import annotations",
            codec[: codec.index("from . import")],
            table[: table.index("from . import")],
            """import pytest
import hashlib
import itertools
from types import SimpleNamespace
from replay_point_table import compare
class Problem(ValueError):
    pass
class Labels:
    def __getattr__(self,k):
        return k
zh_cn=Labels()
def digest(b):
    return hashlib.sha256(b).hexdigest()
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
            codec[codec.index("Encoding =") : codec.index("def id_examples(")],
            """csv_reading=SimpleNamespace(RowFailures=RowFailures,ROW_HINT=ROW_HINT,ID_HINT=ID_HINT)
""",
            table[table.index("FIELDS:") : table.index("def summary(")],
            CASES,
        ]
    )


CASES = r"""
CODECS=["gbk","gb18030","utf-8-sig","utf-8"]
SEPARATORS=["\r","\n","\r\n"]

def fixture(order,sep,codec,bad):
    lines=[["备注"," 北 ","点,号","东"],
           ["私有", "3.32e6","001,甲","+00500001.20"],
           ["私有","3320001","引\"号","500002"]]
    if bad:
        lines.append(lines[1])
        lines.append(["私有","坏值","编号002","500003"])
        lines.extend(["私有","3320002",str(i),v] for i,v in enumerate([
            "1.0000000000000002e8","-100000000.00000001","2e8","1e999","5_0","Inf","","零","1..2"
        ]))
    stream=io.StringIO(newline="")
    writer=csv.writer(stream,lineterminator=sep)
    for row in lines:
        writer.writerow(row[i] for i in order)
    raw=stream.getvalue().encode(codec)
    utf8,record=prepare(raw,codec if codec.startswith("gb") else None,16*1024*1024)
    cols=SiteColumns(id="点,号",x="东",y="北")
    if bad:
        with pytest.raises(RowProblem) as problem:
            project(utf8,cols,len(lines)-1)
        compare(raw,codec,problem.value.report)
        return
    data,mapping,_=project(utf8,cols,len(lines)-1)
    points,_=read_points(data,len(lines)-1)
    east,north=zip(*(coords for _,coords in points),strict=True)
    decoded=raw.decode(codec).encode()
    compare(raw,codec,{
        "bounds":[min(east),min(north),max(east),max(north)],
        "count":len(points),
        "ignored":mapping["ignored_count"],
        "utf8Bytes":record["utf8_bytes"] if record else len(decoded),
        "utf8Sha256":record["utf8_sha256"] if record else digest(decoded),
        "normalizedBytes":mapping["normalized_bytes"],
        "normalizedSha256":mapping["normalized_sha256"],
    })

@pytest.mark.parametrize("codec",CODECS)
@pytest.mark.parametrize("sep",SEPARATORS)
@pytest.mark.parametrize("order",list(itertools.permutations(range(4))))
def test_projection(order,sep,codec):
    fixture(order,sep,codec,False)

@pytest.mark.parametrize("codec",CODECS)
@pytest.mark.parametrize("sep",SEPARATORS)
@pytest.mark.parametrize("order",[(0,1,2,3),(3,0,1,2),(2,3,0,1),(1,2,3,0)])
def test_original_positions(order,sep,codec):
    fixture(order,sep,codec,True)
"""


def run(archive: Path) -> int:
    return run_tests(archive, prepare)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--archive", type=Path, required=True)
    raise SystemExit(run(cli.parse_args().archive))
