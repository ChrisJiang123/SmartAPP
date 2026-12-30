"""Follow the nonnumeric composer hint after each supported map edit."""

import pytest
from sa_agent.work import Service
from sa_tools.project import Project
from test_change import pair
from test_custom_projection import REQUEST
from test_gis import files
from test_lineage import run
from test_projection import points
from test_raster_replacement import PROMPT


@pytest.mark.parametrize(
    ("request_text", "inputs", "field", "edit", "value"),
    [
        (PROMPT, pair(), "threshold", "阈值改成6", 6),
        (REQUEST, points(), "false_east", "东加常数改为710000米", 710000),
        ("离水源 800 米以内的地块有哪些", files(), "radius", "改成 600 米", 600),
        ("半径800米缓冲区", files(), "radius", "改成 600 米", 600),
    ],
)
def test_K11_04_K01_05_hint_does_not_change_a_value_or_repeat_a_version(
    tmp_path, request_text, inputs, field, edit, value
):
    service = Service(Project(tmp_path / "修改建议.smartapp"))
    key = service.db.create()
    old = run(service, key, request_text, inputs)["current"]
    assert old["query"][field] != value
    first = run(service, key, "查看来源")
    assert first["current"] == old and first["entries"][-1]["lineage"]
    revised = run(service, key, edit)["current"]
    assert revised["query"][field] == value and revised["version"] == 2
    assert revised["origins"][field]["turn"] == 3
    checked = run(service, key, "查看来源")
    assert checked["current"] == revised and checked["entries"][-1]["lineage"]
