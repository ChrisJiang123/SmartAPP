import pytest
from sa_agent.intent import parse
from sa_agent.work import Service
from sa_spec.models import Issue
from sa_tools.project import Project
from sa_tools.registry import execute
from test_csv_points import table
from test_service import ready
from test_survey import survey_points


@pytest.mark.parametrize(
    "request_text",
    [
        "帮我计算独立检查点的平面和高程误差，EPSG:4547，椭球高",
        "控制点和检查点使用椭球高，EPSG 4547，精度如何",
        "检查点的平面和高程误差是多少？",
        "测绘精度检查，投影和高程基准都待确认",
    ],
)
def test_K07_03_survey_reference_followup(tmp_path, request_text):
    path = tmp_path / "检核.smartapp"
    service = Service(Project(path))
    k = service.db.create()
    service.submit(k, request_text, [table(survey_points())])
    state = ready(service, k)
    if "4547" not in request_text:
        assert state["pending"] and not state["current"]
        service = Service(Project(path))
        service.submit(k, "计算检查点 RMSE，ＥＰＳＧ：４５４７，椭球高", [])
        state = ready(service, k)
    assert state["current"]["query"]["epsg"] == 4547
    assert "高程均方根误差" in state["entries"][-1]["answer"]


def test_K02_02_K07_03_retry_conflicting_full_sentence(tmp_path):
    service = Service(Project(tmp_path / "检查.smartapp"))
    k = service.db.create()
    service.submit(k, "检查点残差，EPSG:4547，高程基准不详", [table(survey_points())])
    assert ready(service, k)["pending"]
    service.submit(k, "检查点残差，EPSG:4548，椭球高", [])
    state = ready(service, k)
    assert state["pending"] and state["current"] is None
    service.submit(k, "检查点残差，EPSG:4547，椭球高", [])
    assert ready(service, k)["current"]["query"]["datum"] == "椭球高"
    file = table(survey_points()).model_copy(update={"height_datum": "同一项目独立高程"})
    assert execute("survey.fit", {"epsg": 4547, "datum": "椭球高"}, [file]).error == "survey_references"


@pytest.mark.parametrize(
    "text",
    [
        "检查点精度检查，EPSG:4326，椭球高",
        "测绘误差检查，EPSG:4547，帮我出合格证",
        "测绘精度检查，EPSG:4547，椭球高和1985国家高程基准",
        "求七参数并计算检查点残差",
    ],
)
def test_K07_03_reject_without_complete_intent(text):
    with pytest.raises(Issue):
        parse(text, None, True)
