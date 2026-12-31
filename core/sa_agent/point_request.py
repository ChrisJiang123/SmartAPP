"""Space and width are part of a point ID. Parse before text normalization."""

import re

from sa_spec.models import Json

_PREFIX = r"(?:请|帮我)?(?:在图上)?"
_VERSION = r"(?:(?:第\s*([1-9][0-9]{0,17})\s*版|当前版本?|这张图)的?\s*)?"
_LABEL = r'(?:“([^”\r\n]{1,80})”|"([^"\r\n]{1,80})"|([a-zA-Z0-9Ａ-Ｚａ-ｚ０-９_./-]{1,80}))'
_COUNT = re.compile(_PREFIX + _VERSION + r"(?:有几个测点|有多少个?测点|共多少个?点|测点数量是多少)")
_TARGET = r"(?:测点|点号)\s*[:：]?\s*" + _LABEL
_FIND = re.compile(_PREFIX + r"(?:定位|找到|找一下|查找|查看)\s*" + _VERSION + _TARGET)
_WHERE = re.compile(_PREFIX + _VERSION + _TARGET + r"\s*(?:在哪(?:里|儿)?|的位置)")
_NUMBER = re.compile(_PREFIX + _VERSION + r"第\s*" + _LABEL + r"\s*号点在哪(?:里|儿)?")


_PEAK_TYPES = {"平面残差": "horizontal", "高程残差绝对值": "height", "地心残差长度": "spatial"}
_METRIC = r"(平面残差|高程残差的?绝对值|地心残差长度)"
_CHECK = r"(?:独立)?检查点"
_PEAKS = (
    re.compile(_PREFIX + _VERSION + r"哪一?个" + _CHECK + "的?" + _METRIC + "最大"),
    re.compile(_PREFIX + _VERSION + _CHECK + "的?" + _METRIC + r"最大的是哪一?个(?:检查点|点)?"),
    re.compile(_PREFIX + _VERSION + _METRIC + "最大的" + _CHECK + r"是哪一?个(?:点)?"),
    re.compile(_PREFIX + r"(?:定位|找到|找一下|查看|查找)" + _VERSION + _METRIC + "最大的" + _CHECK),
)


_PARCEL = r"(?:地块|宗地)(?:编号)?\s*[:：]?\s*" + _LABEL
_CHANGE_AREA = re.compile(_PREFIX + _VERSION + _PARCEL + r"\s*(?:的?变化面积是多少|变化了多少)")
_PARCELS = (
    _CHANGE_AREA,
    re.compile(_PREFIX + r"(?:定位|找到|找一下|查找|标出|查看)\s*" + _VERSION + _PARCEL),
    re.compile(_PREFIX + _VERSION + _PARCEL + r"\s*(?:在哪(?:里|儿)?|的位置|入选了吗)"),
)


def parcel_request(text: str) -> Json | None:
    raw = text.strip().rstrip("。！？!?").strip()
    for pattern in _PARCELS:
        if match := pattern.fullmatch(raw):
            version, *parts = match.groups()
            params: Json = {"parcel_id": next(part for part in parts if part is not None)}
            if pattern is _CHANGE_AREA:
                params["change_only"] = True
            if version:
                params["version"] = int(version)
            return params
    return None


def point_request(text: str) -> Json | None:
    raw = text.strip().rstrip("。！？!?").strip()
    for peak in _PEAKS:
        if selected := peak.fullmatch(raw):
            version_text, field = selected.groups()
            result: Json = {"peak": _PEAK_TYPES[field.replace("的", "")]}
            if version_text:
                result["version"] = int(version_text)
            return result
    for pattern in (_COUNT, _FIND, _WHERE, _NUMBER):
        match = pattern.fullmatch(raw)
        if match:
            version, *parts = match.groups()
            params: Json = {"version": int(version)} if version else {}
            if parts:
                params["point_id"] = next(part for part in parts if part is not None)
            return params
    return None
