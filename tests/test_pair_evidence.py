"""Numerically equal fields and fragments must not be interchangeable as evidence."""

import pytest
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins
from sa_tools.project import Project
from test_change import pair
from test_lineage import run
from test_origin_timeline import reject, update
from test_project_audit import check


@pytest.mark.parametrize(
    "key,value,quote,words",
    [
        ("band", 1, "第1波段", "比较两期影像，第1波段，阈值1"),
        ("band", 2, "波段２", "对比两期影像，波段２，阈值2"),
        ("band", 2, "２ 波段", "对比两期影像，２ 波段，阈值2"),
        ("band", 2, "第2层", "核对两期影像第2层"),
        ("band", 2, "２波段", "检查两期影像\n２波段"),
        ("threshold", 20.5, "绝对差值阈值２０．５", "第1波段绝对差值阈值２０．５"),
        ("threshold", 5.0, "阈值改为 ５", "阈值改为 ５"),
        ("threshold", 1e-6, "阈值设置为0.000001", "阈值设置为0.000001"),
    ],
)
def test_K18_03_K07_03_reference_replays_exact_number(key, value, quote, words):
    item = {"value": value, "quote": quote, "turn": 1, "source": "user"}
    verify_origins({key: item}, {key: value}, [{"user": words}])


@pytest.mark.parametrize(
    "key,value,quote,words",
    [
        ("band", 1, "阈值1", "第1层，阈值1"),
        ("threshold", 1.0, "第1层", "第1层，阈值1"),
        ("band", 1, "第２层", "比较两期影像，第２层，阈值1"),
        ("band", 1, "波段1", "比较两期影像，波段10，阈值1"),
        ("band", 2, "２波段", "比较两期影像，第１２波段，阈值2"),
        ("band", 1, "1", "比较两期影像，第1层"),
        ("threshold", 2.0, "阈值2", "阈值20"),
        ("threshold", 2.0, "阈值2", "阈值2.5"),
        ("threshold", 2.0, "阈值2", "阈值2 .5"),
        ("threshold", 2.0, "阈值2", "阈值2\n0"),
        ("threshold", 2.0, "阈值2", "阈值2.0.1"),
        ("threshold", 2.0, "阈值2", "变化阈值2"),
        ("threshold", 2.0, "阈值3", "阈值3"),
        ("threshold", 2.0, "2", "阈值2"),
    ],
)
def test_K18_03_K07_03_wrong_role_or_truncated_number_cannot_prove_parameter(key, value, quote, words):
    item = {"value": value, "quote": quote, "turn": 1, "source": "user"}
    with pytest.raises(Issue, match="integrity"):
        verify_origins({key: item}, {key: value}, [{"user": words}])


@pytest.mark.parametrize(
    "name,quote", [("threshold", "阈值１"), ("band", "阈值１０"), ("threshold", "第１层")]
)
def test_K18_03_K07_03_later_audit_catches_altered_quote_even_if_still_in_message(tmp_path, name, quote):
    svc = Service(Project(tmp_path / "数值.smartapp"))
    key = svc.db.create()
    run(svc, key, "比较两期影像，第１层，阈值１０", pair())
    assert not check(svc, key).error
    update(svc, key, 1, lambda data: data["origins"][name].update(quote=quote))
    reject(svc, key, 1)
