"""Parse the full scene comparison; unsupported spatial subsetting must not run."""

import re

from sa_crs.plane import to_geo
from sa_spec.models import Issue, Json

from sa_agent.analysis_conditions import change_terms

# A bare band number must start a clause. Never take a suffix of a code or threshold.
BAND = r"(?:第([1-9]\d{0,4})(?:层|波段)|波段([1-9]\d{0,4})|(?:^|(?<=,))([1-9]\d{0,4})波段)"
LIMIT = r"(?:(?:绝对)?差值?|变化)?阈值(?:设置为|设为|为|取|是|改成|改为|:)?(\d+(?:\.\d+)?)"
SCENE = (
    r"(?:前后两期|两期|双时相)(?:同网格|单波段)?(?:遥感)?"
    r"(?:影像|栅格|geotiff|片子)?(?:的)?"
)
ANALYSIS = (
    rf"(?:请)?(?:对|比较|比一比|对比|计算)?{SCENE}"
    r"(?:(?:做)?(?:绝对差)?(?:变化检测|变化分析|变化|差值|差异(?:有多少)?))?"
    r"|遥感影像变化面积计算"
)


PARCEL_CRS = r"(?:地块|宗地)源(?:坐标系|投影)?epsg:?([1-9]\d{3,4})(?!\d)"
ZONE_WORDS = (
    r"前后|两期|双期|双时相|同网格|单波段|多波段|遥感|影像|栅格|geotiff|共同有效区域|"
    r"按地块|按宗地|汇总|面积|统计|变化|像元数?|取|求|和|先|再|计算|比较|对比|"
    r"检测|的|绝对差值?|差值|并|按|有啥|[?,]"
)


def inspection_request(clean: str) -> Json | None:
    if re.search(r"\d\s+\d", clean):
        return None
    raw = re.sub(r"\s+", "", clean).lower()
    pattern = rf"(?:请|帮我)?(?:检查|核对|预检)(?:一下)?{SCENE},?{BAND}"
    ask = rf"{SCENE},?{BAND}(?:能否|能|可以)(?:直接)?(?:比较|对比|做差)(?:吗)?"
    if match := re.fullmatch(pattern, raw) or re.fullmatch(ask, raw):
        number = int(match[1] or match[2] or match[3])
        if "单波段" in raw and number != 1:
            raise Issue("band_range")
        return {"band": number}
    return None


def change_request(text: str, previous: Json | None) -> Json | None:
    if (
        previous
        and previous.get("zonalPending")
        and (answer := re.fullmatch(r"(?:(?:地块|宗地)源(?:坐标系|投影)?)?epsg:?([1-9]\d{3,4})", text))
    ):
        to_geo(int(answer[1]))
        return dict(previous["zonalPending"]) | {"source": int(answer[1])}
    if previous and "checkedBand" in previous and (answer := re.fullmatch(LIMIT, text)):
        return {"band": previous["checkedBand"], "threshold": float(answer[1])}
    if previous and "threshold" in previous and (update := re.fullmatch(LIMIT, text)):
        return previous | {"threshold": float(update[1])}
    if "阈值" not in text:
        return None
    text = change_terms(text)
    bands = list(re.finditer(BAND, text))
    limits = list(re.finditer(LIMIT, text))
    if len(bands) != 1 or len(limits) != 1:
        return None
    band = int(bands[0][1] or bands[0][2] or bands[0][3])
    if "单波段" in text and band != 1:
        raise Issue("band_range")
    rest = re.sub(LIMIT, "", re.sub(BAND, "", text)).strip(",")
    if re.search(r"按(?:地块|宗地)(?:统计|汇总)", rest):
        if not re.search("变化|差值|面积|像元|绝对差", text):
            raise Issue("zonal_metric")
        codes = re.findall(PARCEL_CRS, rest)
        residual = re.sub(PARCEL_CRS, "", rest)
        if (
            len(codes) > 1
            or not re.search("两期|双期|双时相", residual)
            or re.sub(ZONE_WORDS, "", residual)
        ):
            raise Issue("scope")
        query: Json = {"band": band, "threshold": float(limits[0][1])}
        if not codes:
            return query | {"needParcelSource": True}
        to_geo(int(codes[0]))
        return query | {"source": int(codes[0])}
    rest = re.sub(r",+统计变化面积$", "", rest)
    rest = re.sub(r"^用(?=对比|比较)", "", rest)
    if not re.fullmatch(ANALYSIS, rest):
        raise Issue("scope")
    return {"band": band, "threshold": float(limits[0][1])}
