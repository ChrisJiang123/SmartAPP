"""Space and width are part of a point ID. Parse before text normalization."""

import re
import unicodedata

from sa_spec.distance import RAW_DISTANCE
from sa_spec.models import Json
from sa_spec.phrases import SITE

from sa_agent.area_units import UNIT_PATTERN, canonical_unit

_PREFIX = r"(?:请|帮我)?(?:在图上)?"
_VERSION = r"(?:(?:第\s*([1-9][0-9]{0,17})\s*版|当前版本?|这张图)的?\s*)?"


def _label(bare: str) -> str:
    return r'(?:“([^”\r\n]{1,80})”|"([^"\r\n]{1,80})"|(' + bare + r"))"


_SIMPLE_ID = r"[a-zA-Z0-9Ａ-Ｚａ-ｚ０-９_./-]{1,80}"
_LABEL = _label(_SIMPLE_ID)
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


# A Chinese name needs an explicit boundary before the question, otherwise
# an action or a scope can be mistaken for part of the identifier.
_CHINESE = r"[\u4e00-\u9fff]{1,80}"
_DELIMITED = _label(_SIMPLE_ID + "|" + _CHINESE + r"(?=\s*的)")
_PARCEL = r"(?:地块|宗地)(?!编号(?:为|是))(?:编号)?\s*[:：]?\s*" + _DELIMITED
# Match both orders without rewriting the request or joining adjacent ID tokens.
_NUMBERED_PARCEL = r"(?:第\s*)?" + _LABEL + r"\s*号(?:地块|宗地)"
_ID_FIRST = r"编号(?:为|是)\s*" + _label(_SIMPLE_ID + "|" + _CHINESE) + r"\s*的(?:地块|宗地)"
_ID_LAST = r"(?:地块|宗地)编号(?:为|是)\s*" + _DELIMITED
_OTHER_TARGETS = (_NUMBERED_PARCEL, _ID_FIRST, _ID_LAST)
_PARCEL_TARGETS = (_PARCEL, *_OTHER_TARGETS)
_MEASURE_PREFIX = _PREFIX + r"(?:查一下|查询|查看|查)?\s*" + _VERSION
_CHANGE_AREA = tuple(
    re.compile(_MEASURE_PREFIX + target + r"\s*(?:的?变化面积是多少|变化了多少)")
    for target in _PARCEL_TARGETS
)
_AXES = {"东坐标": "east", "北坐标": "north", "经度": "longitude", "纬度": "latitude"}
_COORD_TARGETS = (_TARGET, r"第\s*" + _LABEL + r"\s*号点")
_AXIS = r"\s*的?\s*(?P<axis>东坐标|北坐标|经度|纬度)"
_COORD_STARTS = tuple(_MEASURE_PREFIX + target + _AXIS for target in _COORD_TARGETS)
_COORDINATES = tuple(
    re.compile(start + r"\s*(?:是?多少\s*(?P<unit>米|度|°)?)?") for start in _COORD_STARTS
)


_RESIDUAL_FIELDS = {
    "东残差": "deltaE",
    "北残差": "deltaN",
    "高差残差": "deltaH",
    "高程残差": "deltaH",
    "平面残差": "horizontal",
    "地心残差长度": "spatial",
}
_RESIDUAL_STARTS = tuple(
    _MEASURE_PREFIX + target + r"\s*的?\s*(" + "|".join(_RESIDUAL_FIELDS) + ")"
    for target in _COORD_TARGETS
)
_RESIDUALS = tuple(re.compile(start + r"\s*(?:是?多少\s*米?)?") for start in _RESIDUAL_STARTS)


def incomplete_residual(text: str) -> bool:
    return any(re.match(start, text.strip()) for start in _RESIDUAL_STARTS)


def incomplete_coordinate(text: str) -> bool:
    # Once a point and an axis are specified, a trailing action must not
    # fall through to a projection change, even with an invalid unit.
    return any(re.match(start, text.strip()) for start in _COORD_STARTS)


_ORIGIN_SUFFIX = (
    r"编号(?:从哪(?:里)?来(?:的)?|来源|是怎么来的|是自动生成的吗"
    r"|(?:取自|来自|是|用的是|用了)哪(?:一?列|个字段))"
)
_ORIGINS = tuple(
    re.compile(_MEASURE_PREFIX + target + r"\s*的?" + _ORIGIN_SUFFIX) for target in _PARCEL_TARGETS
)
_AREA_VALUE = r"(?:(?:是|有)?多少|换算成|换算为)\s*(?P<area_unit>\S+)"
_AREA_FIELDS = (
    ("area", r"的?(?:整块|地块)?面积"),
    ("covered", r"的?已?覆盖面积"),
    ("remaining", r"的?未覆盖面积"),
)
_AREA_WORDS = (
    _AREA_VALUE,
    r"(?:按|用)\s*(?P<area_unit>\S+?)\s*(?:计算|算|表示|显示)",
    r"有?多大",
    r"(?:(?:是|有)?多少)?",
)
_COUNT_WORDS = r"(?:几|多少)个?"
_MISSING_PIXEL = r"(?:无效|缺测)的?像元"
_COUNT_LABELS = (
    (_MISSING_PIXEL, "invalid_count"),
    ("仅前期" + _MISSING_PIXEL, "before_only_invalid_count"),
    ("仅后期" + _MISSING_PIXEL, "after_only_invalid_count"),
    ("两期(?:都|均)" + _MISSING_PIXEL, "both_invalid_count"),
    ("变化像元", "change_count"),
    ("有效像元", "valid_count"),
    ("增加的?像元", "increase_count"),
    ("减少的?像元", "decrease_count"),
    ("(?:未变|不变|没有变化)的?像元", "stable_count"),
)
_PIXEL_LABEL = "(?:" + "|".join(label for label, _ in _COUNT_LABELS) + ")"
_ZONE_METRICS = {
    re.compile(_MEASURE_PREFIX + target + r"\s*的?\s*" + suffix): field
    for target in _PARCEL_TARGETS
    for field, suffix in (
        ("assigned_count", r"(?:像元总?数|总像元数)(?:量)?(?:(?:是|有)?多少)?"),
        ("assigned_count", r"(?:内|里)?(?:一共|共)?有?" + _COUNT_WORDS + "像元"),
        ("change_percent", r"(?:(?:有效像元)?变化率|变化像元(?:占比|比例))(?:(?:是|有)?多少)?"),
        ("valid_percent", r"有效像元(?:占比|比例)(?:(?:是|有)?多少)?"),
        ("valid_percent", r"有效像元占百分之多少"),
        *(
            (field, pattern)
            for label, field in _COUNT_LABELS
            for pattern in (
                r"有?" + _COUNT_WORDS + label,
                label + r"(?:总?数(?:量)?(?:(?:是|有)?多少)?|有" + _COUNT_WORDS + r")",
            )
        ),
    )
}
_MEASURES = {
    re.compile(_MEASURE_PREFIX + target + r"\s*" + suffix): field
    for target in _PARCEL_TARGETS
    for field, suffix in (
        ("coverage_percent", r"的?(?:缓冲区)?覆盖(?:率|比例)(?:(?:是|有)?多少)?"),
        ("coverage_percent", r"被?覆盖了百分之多少"),
        *((field, noun + words) for field, noun in _AREA_FIELDS for words in _AREA_WORDS),
        ("area", r"有?多大"),
        ("area", r"有?多少\s*(?P<area_unit>\S+)"),
        ("covered", r"被?覆盖了多少(?:\s*(?P<area_unit>\S+))?"),
        ("distance", r"的?距离(?:(?:是|有)?多少米?)?"),
        ("distance", rf"(?:距(?:离)?|离)(?P<site>{SITE})(?:有?多远|(?:是|有)?多少米)"),
    )
}


def _locators(target: str) -> tuple[re.Pattern[str], ...]:
    return (
        re.compile(_PREFIX + r"(?:定位|找到|找一下|查找|标出|查看)\s*" + _VERSION + target),
        re.compile(_PREFIX + _VERSION + target + r"\s*(?:在哪(?:里|儿)?|的位置|入选了吗)"),
    )


_NAMED_LOCATIONS = _locators(_PARCEL)
_PARCELS = (
    *_ORIGINS,
    *_CHANGE_AREA,
    *_ZONE_METRICS,
    *_MEASURES,
    *_NAMED_LOCATIONS,
    *(p for target in _OTHER_TARGETS for p in _locators(target)),
)


def _ambiguous_name(name: str) -> bool:
    if name in ("内", "外", "中", "里", "当前", "附近", "这些", "那些", "整体", "变化"):
        return True
    return bool(
        re.search(
            r"的|编号|地块|宗地|以及|和|与|或|改|删除|全部|所有|范围|选中|入选|半径|覆盖|缓冲|距离|合计|总共|每个|第.+块",
            name,
        )
        or re.search(RAW_DISTANCE, name)
    )


_ZONE_INCOMPLETE = tuple(
    re.compile(
        _MEASURE_PREFIX
        + target
        + r"\s*的?\s*(?:变化面积占|变化率|(?:内|里)?(?:一共|共)?(?:有?"
        + _COUNT_WORDS
        + r")?"
        + "(?:"
        + _PIXEL_LABEL
        + "|总?像元|(?:前期|后期|两期)"
        + _MISSING_PIXEL
        + "))"
    )
    for target in _PARCEL_TARGETS
)


def incomplete_zone(text: str) -> bool:
    return any(pattern.match(text.strip()) for pattern in _ZONE_INCOMPLETE)


def parcel_request(text: str) -> Json | None:
    raw = text.strip().rstrip("。！？!?").strip()
    for pattern in _PARCELS:
        if match := pattern.fullmatch(raw):
            version, quoted, ascii_quoted, bare = match.groups()[:4]
            if bare and re.fullmatch(_CHINESE, bare) and _ambiguous_name(bare):
                return None
            if (
                pattern not in _NAMED_LOCATIONS
                and bare
                and re.fullmatch(RAW_DISTANCE, unicodedata.normalize("NFKC", bare).lower())
            ):
                return None
            params: Json = {"parcel_id": quoted or ascii_quoted or bare}
            if pattern in _MEASURES:
                params["measurement"] = _MEASURES[pattern]
                if unit := match.groupdict().get("area_unit"):
                    token = unicodedata.normalize("NFKC", unit).lower()
                    if not UNIT_PATTERN.fullmatch(token):
                        return None
                    params["area_unit"] = canonical_unit(token)
                if site := match.groupdict().get("site"):
                    params["site_label"] = site
            if pattern in _ORIGINS:
                params["identifier_source"] = True
            if pattern in _ZONE_METRICS:
                params["zone_metric"] = _ZONE_METRICS[pattern]
            if pattern in _CHANGE_AREA:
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
    for pattern in _RESIDUALS:
        if match := pattern.fullmatch(raw):
            version, quoted, ascii_quoted, bare, residual = match.groups()
            result = {"point_id": quoted or ascii_quoted or bare, "residual": _RESIDUAL_FIELDS[residual]}
            if version:
                result["version"] = int(version)
            return result
    for pattern in _COORDINATES:
        if match := pattern.fullmatch(raw):
            version, quoted, ascii_quoted, bare, axis, unit = match.groups()
            if unit and (unit == "米") != (axis in ("东坐标", "北坐标")):
                return None
            result = {"point_id": quoted or ascii_quoted or bare, "axis": _AXES[axis]}
            if version:
                result["version"] = int(version)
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
