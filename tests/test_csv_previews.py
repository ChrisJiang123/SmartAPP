"""When two decoders agree on the header, show differing identifiers instead of entire records."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_encoding_context import long_table
from test_gis import files
from test_lineage import run


def ambiguous(kind="point"):
    keys = ["001", "002", "003", "水源01", "水源02", "水源03", "水源04"]
    if kind == "survey":
        return table(
            "role,E,N,H,ref_E,ref_N,ref_H,id\r\n"
            + "".join(
                f"control,{500000 + i},3300000,42,{500100 + i},3300000,43,{key}\r\n"
                for i, key in enumerate(keys)
            ),
            "gbk",
        )
    if kind == "selected":
        heading = "note,N,key,E,EPSG"
        fields = {"site_key": "key", "site_east": "E", "site_north": "N"}
    else:
        heading = "note,N,id,E,EPSG"
        fields = {}
    return table(
        heading
        + "\r\n"
        + "".join(f'"secret,{i}",3300000,{key},{500000 + i},4547\r\n' for i, key in enumerate(keys)),
        "gbk",
        **fields,
    )


@pytest.mark.parametrize("kind", ["point", "selected", "survey"])
def test_K18_03_K01_03_first_three_non_ascii_ids_follow_header_order(kind):
    file = ambiguous(kind)
    original = file.model_dump()
    answer = execute("data.check", {}, [file])
    assert answer.error == "encoding" and not answer.result
    options = answer.choice["options"]
    for codec, word in [("gbk", "水源"), ("utf-8", "ˮԴ")]:
        sample = options[codec]
        assert all(word + suffix in sample for suffix in ["01", "02", "03"])
        assert word + "04" not in sample and len(sample) <= 60
        assert not any(s in sample for s in ("secret", "3300000", "500003", "control", "001"))
    assert file.model_dump() == original


@pytest.mark.parametrize("size", [12, 56, 76])
def test_K01_03_long_ids_show_distinguishing_text_without_nearby_coordinates(size):
    prefix = "A" * size
    doc = table("E,id,N,EPSG\n500000," + prefix + "水源,3300000,4547", "gbk")
    options = execute("data.check", {}, [doc]).choice["options"]
    assert "水源" in options["gbk"] and "ˮԴ" in options["utf-8"]
    assert not any(part in str(options) for part in ["500000", "3300000", "4547"])


def test_K01_03_if_only_note_differs_show_one_field_not_the_record():
    choice = execute("data.check", {}, long_table("abc")).choice
    assert "水源" in choice["options"]["gbk"]
    assert not any(s in str(choice["options"]) for s in ("001", "3300000", "500000", "4547"))


def test_K18_03_repeat_encoding_choice_after_reopen(tmp_path):
    path = tmp_path / "解码.smartapp"
    app = Service(Project(path))
    key = app.db.create()
    doc = ambiguous()
    first = run(app, key, "离水源500米以内的地块有哪些", [doc, files()[1]])
    assert first["pending"] and not first["current"]
    option = next(o for o in first["entries"][-1]["options"] if "水源03" in o)
    second = run(Service(Project(path)), key, option)["current"]
    assert second["pointReadings"][0]["encoding"] == "gbk"
    assert second["pointReadings"][0]["count"] == 7


def test_K01_03_broken_record_only_shows_the_differing_fragment():
    item = long_table("A" * 2050)[0]
    report = execute("data.check", {}, [item])
    assert report.choice["options"] == {"utf-8": "ˮԴ", "gbk": "水源"}
    chosen = item.model_copy(update={"codec": "gbk"})
    assert execute("data.check", {}, [chosen]).error == "csv_rows"
