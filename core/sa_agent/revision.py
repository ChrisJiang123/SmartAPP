"""One verified buffer revision with an optional request to prepare the results."""

import re
import unicodedata
from typing import NamedTuple

from sa_spec.models import Issue

from sa_agent import area_units, radius_request
from sa_agent.distance import RAW_DISTANCE


class RadiusChange(NamedTuple):
    radius_m: float
    export_requested: bool


class AreaUnitChange(NamedTuple):
    unit: area_units.AreaUnit
    export_requested: bool


RADIUS_REVISION = re.compile(
    r"(?:请)?(?:帮我)?(?:再)?(?:(?:把|将)?(?:(?:刚才|当前|上次)的)?(?:缓冲(?:区)?的?)?半径)?"
    r"(?:修改为|调整为|调整到|改成|改为|改到|设为|设置为|换成)"
    rf"(?P<value>{RAW_DISTANCE}|\d+(?:\.\d+)?万米)"
    r"(?:[,。]?(?:其他|其它|其余)(?:条件|参数)?(?:不变|保持不变))?"
    r"(?:[,。]?(?:重新统计|重新计算|重算|再算一次|重新运行))?"
)

PACKAGE = re.compile(r"[,。]?(?:并|再)?导出(?:缓冲区成果包|成果包|成果|zip)?$")


def parse_change(message: str) -> RadiusChange | AreaUnitChange:
    text = unicodedata.normalize("NFKC", message).strip()
    if re.search(r"[\d.]\s+[\d.]", text):
        raise Issue("number")
    compact = re.sub(r"\s+", "", text).lower().rstrip("。!！")
    export = PACKAGE.search(compact)
    clause = compact[: export.start()] if export else compact
    if unit := area_units.revision(clause):
        return AreaUnitChange(unit, bool(export))
    if radius := RADIUS_REVISION.fullmatch(clause):
        metres = radius_request.metres(radius["value"])
        return RadiusChange(float(metres[:-1]), bool(export))
    raise Issue("scope")


def parse_radius_change(message: str) -> RadiusChange:
    change = parse_change(message)
    if not isinstance(change, RadiusChange):
        raise Issue("scope")
    return change
