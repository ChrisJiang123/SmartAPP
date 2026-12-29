"""A saved radius is justified by the exact distance, including its unit."""

import pytest
from sa_spec.models import Issue
from sa_spec.provenance import verify_origins


def verify(value, quote, statement):
    origin = {"source": "user", "turn": 1, "value": value, "quote": quote}
    verify_origins({"radius": origin}, {"radius": value}, [{"user": statement}])


@pytest.mark.parametrize(
    "value,quote",
    [
        (500.0, "半个公里"),
        (3500.0, "三公里半"),
        (10000.0, "1万米"),
        (800.0, "０．８ 公里"),
        (100.0, "１００米"),
        (230.0, "两百三十米"),
        (0.5, "半米"),
        (500.0, "0.5 KM"),
        (1500.0, "一千五百米"),
        (12000.0, "一万二千米"),
    ],
)
def test_K18_03_K07_03_exact_metric_quote_survives_replay(value, quote):
    verify(value, quote, "学校周边 " + quote + " 做缓冲，面积用亩")
    verify(value, quote, "源 EPSG:4547\n" + quote + "\n输出未覆盖面")


@pytest.mark.parametrize(
    "value,quote,phrase",
    [
        (500.0, "500米", "改为1500米"),
        (500.0, "５００米", "缓冲区半径１ ５００米"),
        (500.0, "五百米", "一千五百米以内"),
        (500.0, "500米", "换成0.500米"),
        (500.0, "半公里", "改成三公里半公里"),
        (500.0, "500", "半径500米"),
        (500.0, "5米", "周边5米"),
        (500.0, "0.5公里", "改为10.5公里"),
        (500.0, "半公里", "改为半公里半"),
        (1000.0, "1公里", "半径1公里半"),
        (800.0, "800米", "改成800米每秒"),
        (100.0, "100m", "半径100m²"),
        (14.0, "14米", "原始坐标 EPSG:4514米"),
        (15.0, "十五米", "负十五米"),
        (15.0, "15米", "半径-15米"),
        (15.0, "15米", "半径15米²"),
        (500.0, "500米", "5\n500米"),
    ],
)
def test_K18_03_K07_03_number_suffix_or_wrong_dimension_cannot_prove_radius(value, quote, phrase):
    with pytest.raises(Issue, match="integrity"):
        verify(value, quote, phrase)
