"""The known role belongs in the read error. Never echo the offending keys or contents."""

from hashlib import sha256

import pytest
from sa_data import formats
from sa_spec.models import DetailedIssue
from sa_tools.registry import execute
from test_geojson_roles import ambiguous, inputs
from test_gis import files

from tools import replay_migrated as replay


def test_K18_03_replay_multiple_imports_without_modifying_assertions():
    suite = replay.SUITES["test_core_formats.py"]
    assert suite.digest == "3a2b27dba2f4f37e4a651bd0a390a244aeca17d4c0b8610bfbf914f08bc6532c"
    raw = b"from lib import a\nfrom layer import b\nassert a(23)==b(3)"
    fake = replay.Suite(
        sha256(raw).hexdigest(),
        "from lib import ",
        "from updated import ",
        (("from layer import ", "from data import "),),
    )
    assert replay.redirect(fake, raw) == b"from updated import a\nfrom data import b\nassert a(23)==b(3)"
    with pytest.raises(ValueError):
        replay.redirect(fake._replace(additional=(("from unknown import ", "from data import "),)), raw)


@pytest.mark.parametrize("parcel,term", [(True, "地块"), (False, "点位"), (None, "图层")])
def test_K01_03_K18_03_ambiguous_fields_report_the_role_and_filename_only(parcel, term):
    data = b'{"type":"FeatureCollection","features":[],"private":false,"private":1}'
    with pytest.raises(DetailedIssue) as caught:
        formats.read_geojson(data, parcel=parcel, name="测区.geojson")
    assert str(caught.value) == "field_repeat"
    assert term in caught.value.notice and "测区.geojson" in caught.value.notice
    assert "private" not in caught.value.notice


@pytest.mark.parametrize("case", ["id", "epsg", "field", "list", "escaped"])
def test_K18_03_K01_03_registered_commands_apply_only_declared_roles(case):
    cmd, params, layers, i = inputs("zone")
    bad = ambiguous(layers[i], case)
    point = ambiguous(files()[0], case)
    for command, query, docs, role in (
        (cmd, params, [*layers[:i], bad], "地块"),
        ("data.parcel_check", {}, [bad], "地块"),
        ("crs.project", {"title": "投影", "meridian": 114, "prefix": False}, [point], "点位"),
    ):
        result = execute(command, query, docs)
        assert result.error == "field_repeat" and not result.result
        assert any(role in n and docs[-1].name in n for n in result.notices)
        assert "private" not in str(result)


@pytest.mark.parametrize("case", ["field", "id", "escaped"])
def test_K18_03_K01_03_preserve_filename_and_role_in_the_chat(tmp_path, case):
    from sa_agent.work import Service
    from sa_tools.project import Project
    from test_geojson_roles import TEXT
    from test_lineage import run

    app = Service(Project(tmp_path / "分区.smartapp"))
    k = app.db.create()
    _, _, layers, i = inputs("zone")
    prior = run(app, k, TEXT, layers)["current"]
    outcome = run(app, k, TEXT, [*layers[:i], ambiguous(layers[i], case)])
    answer = outcome["entries"][-1]["answer"]
    assert prior == outcome["current"] and "地块" in answer
    assert layers[i].name in answer and "private" not in answer
