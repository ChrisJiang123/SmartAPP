import csv
import io
import json
from pathlib import Path

import pytest
from sa_agent.work import Service
from sa_data.formats import (
    DuplicateField,
    IdentifierTypeError,
    InvalidCollection,
    InvalidGeoJSON,
    InvalidIdentifier,
    InvalidProperties,
    check_id,
    csv_bytes,
    decode_geojson,
)
from sa_data.zonal import FIELDS, csv_rows
from sa_spec.models import File
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, files
from test_lineage import run
from test_projection import points


def test_K18_03_csv_identifier_reversible():
    raw = csv_bytes(
        ["=编号", " +值", "'说明", "备注"],
        [["0001", -12.5, "  @点", '中文,"\r\n行'], ["'0001", 0, "''", None]],
    )
    assert raw == (
        "'=编号,' +值,''说明,备注\r\n0001,-12.5,'  @点,\"中文,\"\"\r\n行\"\r\n''0001,0,''',\r\n"
    ).encode("utf-8-sig")
    ids = ["001", "+5", "-2", "@A", "=1+1", "'001", "'=1+1", "''", "  @B", "普通"]
    values = dict.fromkeys(
        (*FIELDS, "parcelArea", "gridArea", "pixels", "valid", "shared", "changed", "area"), 0
    )
    rows = [dict(values, id=key, status="ok") for key in ids]
    encoded = csv_rows({"rows": rows})
    parsed = list(csv.DictReader(io.StringIO(encoded.decode("utf-8-sig"))))
    assert [r["id"].removeprefix("'") for r in parsed] == ids
    assert rows[5]["id"] == "'001"


def test_K18_03_identifier_contract():
    for key in ("001", "0", "'=1", "字" * 80, "9" * 80, "-" + "1" * 79):
        assert check_id(" " + key + " ") == key
    assert check_id(10**79) == "1" + "0" * 79
    for invalid in (True, False, 2.0, None, b"a", {}):
        with pytest.raises(IdentifierTypeError):
            check_id(invalid)
    for bad in (" ", "\t", "内\n部", "a" * 81, -(10**79), 10**80, 10**5000):
        with pytest.raises(InvalidIdentifier) as error:
            check_id(bad)
        assert error.value.args == ()


def test_K01_02_geojson_scope_and_errors():
    doc = {
        "type": "FeatureCollection",
        "features": [
            {"type": "Feature", "id": "01", "properties": {"id": 1}},
            {"type": "Feature", "id": "02", "properties": None},
            {"type": "Feature", "id": "03"},
        ],
    }
    raw = json.dumps(doc).encode("utf-8-sig")
    assert decode_geojson(raw) == doc
    with pytest.raises(DuplicateField) as error:
        decode_geojson(raw.replace(b'"id": 1', b'"id": 1,"\\u0069d": 2'))
    assert not error.value.args
    with pytest.raises(InvalidProperties) as invalid:
        decode_geojson(raw.replace(b"null", b'["secret"]'))
    assert invalid.value.position == 2 and "secret" not in str(invalid.value)
    for raw in (b"[]", b'{"type":"Feature"}', b'{"type":"FeatureCollection","features":{}}'):
        with pytest.raises(InvalidCollection):
            decode_geojson(raw)
    for raw in (b"\xffsecret", b'{"secret":', b"[" * 2000 + b"]" * 2000):
        with pytest.raises(InvalidGeoJSON) as exc:
            decode_geojson(raw)
        assert not exc.value.args


@pytest.mark.parametrize("key", ["type", "features", "id", "name", "coordinates", "properties"])
def test_K01_03_nested_duplicate_fields_block_all_paths(key):
    src = points()[0]
    src.content = src.content.replace(f'"{key}":', f'"{key}":"discarded","{key}":', 1)
    for name in ("data.summary", "data.check"):
        r = execute(name, {}, [src])
        assert r.result["issues"] == ["field_repeat"]
        assert "discarded" not in str(r)
    out = execute("crs.project", {"title": "点表", "meridian": 114, "prefix": False}, [src])
    assert out.error == "field_repeat" and not out.result and "discarded" not in str(out)


@pytest.mark.parametrize("v", [[], 0, False, "", "secret", ["secret"]])
def test_K01_03_invalid_properties_position(v):
    data = files()
    obj = json.loads(data[1].content)
    obj["features"][1]["properties"] = v
    data[1].content = json.dumps(obj)
    examined = execute("data.summary", {}, data)
    assert examined.result["issues"] == ["properties"]
    assert "第 2 个" in examined.result["summary"]
    assert "secret" not in examined.result["summary"]
    result = execute("gis.near", Q, data)
    assert result.error == "properties" and "第 2 个" in result.notices[0]
    assert "secret" not in str(result)


@pytest.mark.parametrize("val", ["NaN", "Infinity", "-Infinity", "1e9999"])
def test_K01_03_never_accept_nonfinite_properties(val):
    src = files()[0]
    src.content = src.content.replace('"properties": {}', '"properties":{"a":' + val + "}")
    assert execute("data.check", {}, [src]).result["issues"] == ["json"]


def test_K01_03_normalization_preserves_inputs_and_checks_collisions(tmp_path: Path):
    data = files()
    obj = json.loads(data[1].content)
    obj["features"][0]["id"] = "  001  "
    original = data[1].content = json.dumps(obj)
    outcome = execute("gis.near", Q, data)
    assert outcome.result["rows"][0]["id"] == "001"
    assert any("首尾空白" in note for note in outcome.notices)
    assert "首尾空白" in execute("data.summary", {}, data).result["summary"]
    assert data[1].content == original
    obj["features"][2]["id"] = "001"
    data[1].content = json.dumps(obj)
    assert execute("gis.near", Q, data).error == "duplicate"
    app = Service(Project(tmp_path / "字段.smartapp"))
    k = app.db.create()
    first = run(app, k, "用示例数据试试")["current"]
    bad = File(name="地块.geojson", content=original.replace('"id":', '"id":"hidden","id":', 1))
    checked = run(app, k, "这份数据有什么问题", [bad])
    assert checked["current"] == first and "重复字段" in checked["entries"][-1]["answer"]
    assert "hidden" not in str(checked["entries"][-1])
