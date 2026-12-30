"""Keep ambiguous text visible after choosing a CSV encoding without printing another reading."""

import base64
import codecs

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_gis import Q, files
from test_lineage import run
from test_survey import Q as FIT
from test_survey import survey_points


def sheet(survey, label="学校", encoding="gbk", **opts):
    text = (
        survey_points().replace("000,control", label + ",control", 1)
        if survey
        else ("id,E,N,EPSG\r\n" + label + ",500000,3320000,4547\n")
    )
    return table(text, encoding, **opts)


@pytest.mark.parametrize(
    "codec,alternative", [("gbk", "UTF-8"), ("gb18030", "UTF-8"), ("utf-8", "GB18030")]
)
@pytest.mark.parametrize("survey", [False, True])
def test_K18_03_K01_03_disclose_other_reading_only_after_selection(codec, alternative, survey):
    doc = sheet(survey)
    assert execute("data.check", {}, [doc]).error == "encoding"
    selected = doc.model_copy(update={"codec": codec})
    original = selected.model_dump()
    reports = [execute("data.check", {}, [selected])]
    if survey:
        reports.append(execute("survey.fit", FIT, [selected]))
    else:
        reports.append(execute("gis.buffer", Q, [selected, files()[1]]))
    for report in reports:
        assert not report.error and report.result
        (notice,) = [line for line in report.notices if "也能读取" in line]
        assert alternative + " 也能读取" in notice and codec.upper() in notice
        assert "学校" not in notice and "ѧУ" not in notice
    assert selected.model_dump() == original


@pytest.mark.parametrize("survey", [False, True])
@pytest.mark.parametrize(
    "label,encoding,codec",
    [
        ("abc", "gbk", "gb18030"),
        ("武昌", "gbk", "gbk"),
        ("𠮷", "gb18030", "gb18030"),
        ("ѧУ", "utf-8-sig", "utf-8"),
    ],
)
def test_K18_03_no_notice_for_equivalent_text_or_bom(survey, label, encoding, codec):
    selected = sheet(survey, label, encoding, codec=codec)
    report = execute("data.check", {}, [selected])
    assert not report.error and not any("也能读取" in line for line in report.notices)


def test_K18_03_bom_prevents_an_incompatible_override():
    doc = sheet(False, codec="gbk")
    doc.content = base64.b64encode(codecs.BOM_UTF8 + base64.b64decode(doc.content)).decode()
    assert execute("data.check", {}, [doc]).error == "csv_encoding"


def test_K18_03_K01_05_keep_reading_in_followup_after_reopen(tmp_path):
    path = tmp_path / "编码.smartapp"
    svc = Service(Project(path))
    key = svc.db.create()
    answer = run(svc, key, "离水源500米以内的地块有哪些", [sheet(False), files()[1]])
    option = next(o for o in answer["entries"][-1]["options"] if "学校" in o)
    first = run(svc, key, option)
    second = run(Service(Project(path)), key, "改为100米")
    for reply in (first, second):
        assert reply["current"]["pointReadings"][0]["encoding"] == "gbk"
        assert "UTF-8 也能读取" in str(reply["entries"][-1])
        assert "ѧУ" not in str(reply["entries"][-1])
