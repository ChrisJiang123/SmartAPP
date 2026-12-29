"""Exercise conflicting GeoJSON members at the same entry points as the archived backend."""

import json

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_gis import Q, files
from test_lineage import run
from test_zonal import PARAMS, pair, parcels

TEXT = "比较两期影像，第1波段，阈值5，按地块统计变化面积，地块源EPSG:4547"
ROLES = ("point", "polygon", "zone")


def inputs(role):
    if role == "zone":
        return "rs.zonal", PARAMS, [*pair(), parcels([(0, -20, 40, 0)])], 2
    return "gis.near", Q, files(), 0 if role == "point" else 1


def ambiguous(file, case):
    raw = file.content
    old = json.dumps(json.loads(raw)["features"][0]["geometry"]["coordinates"])
    coords = '"coordinates": ' + old
    match, changed = {
        "before": (coords, '"coordinates":[500020,3320995],' + coords),
        "escaped": (coords, coords + r',"coord\u0069nates":[500020,3320995]'),
        "same": (coords, coords + "," + coords),
        "field": ('"properties": {}', '"properties":{"private-key":1,"private-key":2}'),
        "list": ('"features":', '"features":[],"features":'),
        "epsg": ('"name":', '"name":"EPSG:4490","name":'),
        "id": ('"id":', r'"id":"private-target","\u0069d":'),
    }[case]
    assert match in raw
    return file.model_copy(update={"content": raw.replace(match, changed, 1)})


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("case", ["before", "escaped", "same", "field", "list", "epsg", "id"])
def test_K18_03_K01_03_ambiguous_fields_per_input_role(role, case):
    cmd, params, sources, i = inputs(role)
    sources[i] = item = ambiguous(sources[i], case)
    before = item.content
    checked = execute("data.check", {}, [item])
    assert checked.result["issues"] == ["field_repeat"]
    result = execute(cmd, params, sources)
    assert result.error == "field_repeat" and not result.result
    assert not any(token in str([checked, result]) for token in ("private", "500020", "3320995"))
    assert before == item.content


@pytest.mark.parametrize("role", ROLES)
@pytest.mark.parametrize("value", [[], False, 0, "", ["private"]])
def test_K18_03_K01_03_malformed_properties_do_not_supply_ids(role, value):
    cmd, params, sources, i = inputs(role)
    item = sources[i]
    doc = json.loads(item.content)
    feature = doc["features"][0]
    del feature["id"]
    feature["properties"] = value
    item.content = json.dumps(doc)
    checked = execute("data.check", {}, [item])
    assert checked.result["issues"] == ["properties"]
    result = execute(cmd, params, sources)
    assert result.error == "properties" and not result.result
    assert "第 1 个" in result.notices[0] and "private" not in str([checked, result])


def test_K18_03_K01_04_reopened_project_never_reuses_ambiguous_zone(tmp_path):
    path = tmp_path / "归属.smartapp"
    svc = Service(Project(path))
    key = svc.db.create()
    _, _, source, _ = inputs("zone")
    first = run(svc, key, TEXT, source)["current"]
    assert first["zonal"]["changed"] == 2
    svc = Service(Project(path))
    for case in ("same", "id", "escaped", "field"):
        attempt = run(svc, key, TEXT, [*source[:2], ambiguous(source[-1], case)])
        assert attempt["current"] == first
        answer = attempt["entries"][-1]["answer"]
        assert "重复字段" in answer and "private" not in answer
    updated = run(svc, key, TEXT.replace("阈值5", "阈值4"), source)["current"]
    assert updated["version"] == 2 and updated["zonal"]["changed"] == 3
    assert len(svc.db.lineage(key, 2)) == 2
