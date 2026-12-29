"""Validate the original projection fragment, not just a matching substring or number."""

from copy import deepcopy

import pytest
from sa_agent.gis_origins import gis_origins
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_declared_buffer import school
from test_lineage import run


def claim(sentence):
    query = parse(sentence, None, True).query
    entries = [{"user": sentence}]
    records = gis_origins(query, [sentence], {}, entries)
    return records, query, entries


@pytest.mark.parametrize(
    "key,wrong",
    [
        ("source", "计算投影 EPSG:4547"),
        ("epsg", "源 EPSG:4547"),
        ("epsg", "EPSG:4547"),
        ("source", "4547"),
        ("source", "4547米"),
        ("epsg", "学校"),
    ],
)
def test_K07_03_K18_03_equal_numbers_have_different_purposes(key, wrong):
    records, params, entries = claim("源 EPSG:4547，计算投影 EPSG:4547，学校周边4547米缓冲区")
    assert records["source"]["quote"] == "源 EPSG:4547"
    assert records["epsg"]["quote"] == "计算投影 EPSG:4547"
    verify_origins(records, params, entries)
    bad = deepcopy(records)
    bad[key]["quote"] = wrong
    with pytest.raises(Issue, match="integrity"):
        verify_origins(bad, params, entries)


@pytest.mark.parametrize("key", ["source", "epsg", "shared_crs"])
def test_K07_03_K02_02_shared_declaration_must_cite_the_same_code(key):
    records, params, entries = claim("学校周边100米缓冲区，按 ＥＰＳＧ：４５４７")
    assert records[key]["quote"] == "按 ＥＰＳＧ：４５４７"
    verify_origins(records, params, entries)
    bad = deepcopy(records)
    bad[key]["quote"] = "100米"
    with pytest.raises(Issue, match="integrity"):
        verify_origins(bad, params, entries)


@pytest.mark.parametrize("replacement", ["源 EPSG:45478", "源 EPSG:4547米", "目标 EPSG:4547"])
def test_K07_03_reject_role_or_suffix_change(replacement):
    sentence = "源 EPSG:4547，学校100米缓冲区，计算投影 EPSG:4526"
    records, params, _ = claim(sentence)
    raw = sentence.replace("源 EPSG:4547", replacement)
    records["source"]["quote"] = "EPSG:4547"
    with pytest.raises(Issue, match="integrity"):
        verify_origins(records, params, [{"user": raw}])


def test_K07_03_K01_04_bare_answer_keeps_the_open_role(tmp_path):
    path = tmp_path / "原句.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    run(app, key, "学校周边100米缓冲区，源 EPSG:4547", school())
    run(Service(Project(path)), key, "ＥＰＳＧ：４５４７")
    result = run(Service(Project(path)), key, "改成 120 米")["current"]
    proof = result["origins"]
    assert proof["source"]["turn"] == 1 and proof["epsg"]["turn"] == 2
    assert proof["epsg"]["quote"] == "ＥＰＳＧ：４５４７"
    assert app.db.lineage(key, 2)[-1]["origins"] == proof
