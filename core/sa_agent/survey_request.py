"""Explicitly scoped control/check-point questions and their common reference frame."""

import re
import unicodedata

from sa_crs.plane import to_geo
from sa_spec.models import Issue, Json
from sa_spec.survey_phrases import DATUM

from sa_agent.survey_basis import CODE, HEIGHT, height, projection, uncertain_basis

__all__ = ["CODE", "DATUM", "survey_request", "uncertain_basis"]
ACTION = r"(?:平面)?四参数|检查点|控制点|测绘精度|测绘误差"
WORDS = (
    r"请|帮我|帮忙|核对|看看|求解|求|解算|平差|拟合|算一下|计算|算|测绘|独立|"
    r"平面|四参数|精度|控制点|检查点|检查|误差|残差|均方根|rmse|高程平移|高程|"
    r"点表|共同|投影|使用|用|采用|做|按|的|和|与|并|如何|是多少|多少|,"
)
OFFSET_QUESTION = re.compile(
    r"(?:请|帮我|帮忙)?(?:用控制点对齐后,?)?(?:看看|看一下|算一下|算算)?"
    r"(?:这些|这批)?(?:独立)?检查点(?:的?误差有多大|(?:还)?(?:偏|差)了?(?:多少|多远))"
)
DISTRIBUTION = re.compile(
    r"(?:请|帮我)?(?:核对|看看|检查一下|查看)?(?:哪些)?(?:独立)?检查点(?:是否|都|是不是)?"
    r"在控制点凸包(?:范围)?(?:内|外)(?:吗)?[?]?"
)


def reenter_projection(text: str) -> str | None:
    """Mark one isolated malformed declaration for re-entry, never correct its digits."""
    parts = re.split(r"([，,；;、。])", text)
    if len(parts) < 5:
        return None
    found = None
    for i in range(0, len(parts), 2):
        token = unicodedata.normalize("NFKC", parts[i]).strip().lower()
        match = re.fullmatch(
            r"(?:(?:平面|共同|计算)?投影\s*)?epsg\s*:?\s*([0-9 ]*(?:\.\s*[0-9]+)?)", token
        )
        if match:
            code = match[1].strip()
            if re.fullmatch("[1-9][0-9]{3,5}", code) or re.search(r"[0-9]{4,} +[0-9]{4,}", code):
                return None
        elif not re.fullmatch(r"(?:(?:计算|平面|共同)?投影|坐标系)\s*(?:是|为|:)\s*[0-9]{0,5}", token):
            continue
        if found is not None:
            return None
        found = i
    if found is None:
        return None
    parts[found] = "投影待核实"
    revised = "".join(parts)
    try:
        known = survey_request(revised)
    except Issue:
        return None
    return revised if known and set(known) == {"datum"} else None


def survey_request(text: str, *, reference_reply: bool = False) -> Json | None:
    # Keep the space between a complete code and the height datum's year.
    # Other spaces between digits must never create a new EPSG code.
    split = re.sub(r"(?<=[0-9])\s+(?=1985\s*国家高程基准)", ",", text)
    raw = re.sub(r"\s+", "", split).strip("。！？!?").lower()
    pair = reference_reply and bool(
        re.fullmatch(rf"(?:{CODE})[,、;](?:{DATUM})|(?:{DATUM})[,、;](?:{CODE})", raw)
    )
    if not pair and not re.search(ACTION, raw):
        return None
    if re.search(r"\d\s+\d", split):
        raise Issue("split_code")
    raw = re.sub(r"坐标系[:是]?(?=epsg)", "", raw).replace("、", ",").replace(";", ",")
    raw, missing = uncertain_basis(raw)
    raw = re.sub(rf"(?:共同)?(?:{HEIGHT})(?:均为|为|采用|使用)(?=(?:{DATUM}))", "", raw)
    raw = re.sub(r"(?:源和参考点的)?(?:共同|平面)?投影均?(?:采用|为|使用)(?=epsg)", "", raw)
    rest, explicit = projection(raw)
    datum = height(rest)
    if ("epsg" in missing and explicit) or ("datum" in missing and datum):
        raise Issue("survey_references")
    rest = re.sub(DATUM, ",", rest)
    scope = rest.strip(",")
    if not pair and not DISTRIBUTION.fullmatch(scope) and not OFFSET_QUESTION.fullmatch(scope):
        if re.sub(WORDS, "", rest):
            raise Issue("scope")
        if "四参数" not in raw and not re.search("误差|残差|精度|rmse|均方根", raw):
            raise Issue("scope")
    q: Json = {}
    if explicit:
        code = explicit["epsg"]
        if to_geo(code) == code or code == 3857:
            raise Issue("survey_extent")
        q["epsg"] = code
    if datum:
        q["datum"] = datum
    return q
