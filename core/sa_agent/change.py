"""Parse the full scene comparison; unsupported spatial subsetting must not run."""

import re

from sa_spec.models import Issue, Json

BAND = r"(?:第([1-9]\d{0,4})(?:层|波段)|波段([1-9]\d{0,4}))"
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


def change_request(text: str, previous: Json | None) -> Json | None:
    if previous and "threshold" in previous and (update := re.fullmatch(LIMIT, text)):
        return previous | {"threshold": float(update[1])}
    if "阈值" not in text:
        return None
    bands = list(re.finditer(BAND, text))
    limits = list(re.finditer(LIMIT, text))
    if len(bands) != 1 or len(limits) != 1:
        return None
    band = int(bands[0][1] or bands[0][2])
    if "单波段" in text and band != 1:
        raise Issue("band_range")
    rest = re.sub(LIMIT, "", re.sub(BAND, "", text)).strip(",")
    rest = re.sub(r",+统计变化面积$", "", rest)
    rest = re.sub(r"^用(?=对比|比较)", "", rest)
    if not re.fullmatch(ANALYSIS, rest):
        raise Issue("scope")
    return {"band": band, "threshold": float(limits[0][1])}
