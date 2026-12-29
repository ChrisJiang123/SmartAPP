"""Explicitly scoped control/check-point questions and their common reference frame."""

import re
import unicodedata

from sa_crs.plane import to_geo
from sa_crs.roles import has_alternative, has_competing_code
from sa_spec.models import Issue, Json

CODE = r"epsg:?([1-9][0-9]{3,4})(?!\d)"
DATUM = r"1985国家高程基准|椭球高|同一项目独立高程"
ACTION = r"(?:平面)?四参数|检查点|控制点|测绘精度|测绘误差"
WORDS = (
    r"请|帮我|帮忙|核对|看看|求解|求|解算|平差|拟合|算一下|计算|算|测绘|独立|"
    r"平面|四参数|精度|控制点|检查点|检查|误差|残差|均方根|rmse|高程平移|高程|"
    r"点表|共同|投影|使用|用|采用|做|按|的|和|与|并|如何|是多少|多少|,"
)
UNVERIFIED = r"不详|未知|待核实|未标注|未说明|待确认|未提供|不清楚|不知道|不确定|待核对|未核实|暂未确认|没提供|未填写|没核对"
REFERENCE = r"(?:共同|平面)?(?:投影(?:编号)?|坐标系|epsg(?:编号)?)"
HEIGHT = r"高程基准|垂直基准|高程系统"
MISSING = re.compile(
    rf"(?P<both>{REFERENCE}(?:和|与|,)(?:{HEIGHT})(?:均|都)?(?:{UNVERIFIED}))"
    rf"|(?P<epsg>不知道(?:点表的)?坐标系|{REFERENCE}(?::|也|都)?(?:{UNVERIFIED})"
    rf"|{REFERENCE}(?:由)?(?:你|您)(?:来)?(?:决定|定|选)|{REFERENCE}先随意选)"
    rf"|(?P<datum>(?:{HEIGHT})(?::|也|都)?(?:{UNVERIFIED}))"
)


def uncertain_basis(text: str) -> tuple[str, set[str]]:
    raw = (
        re.sub(r"\s+", "", unicodedata.normalize("NFKC", text))
        .lower()
        .replace("、", ",")
        .replace(";", ",")
    )
    missing: set[str] = set()
    for match in MISSING.finditer(raw):
        fields = {"epsg", "datum"} if match["both"] else {"epsg"} if match["epsg"] else {"datum"}
        if fields & missing:
            raise Issue("survey_references")
        missing.update(fields)
    return MISSING.sub(",", raw), missing


DISTRIBUTION = re.compile(
    r"(?:请|帮我)?(?:核对|看看|检查一下|查看)?(?:哪些)?(?:独立)?检查点(?:是否|都|是不是)?"
    r"在控制点凸包(?:范围)?(?:内|外)(?:吗)?[?]?"
)


def survey_request(text: str) -> Json | None:
    # Keep the space between a complete code and the height datum's year.
    # Other spaces between digits must never create a new EPSG code.
    split = re.sub(r"(?<=[0-9])\s+(?=1985\s*国家高程基准)", ",", text)
    raw = re.sub(r"\s+", "", split).strip("。！？!?").lower()
    if not re.search(ACTION, raw):
        return None
    if re.search(r"\d\s+\d", split):
        raise Issue("split_code")
    raw = re.sub(r"坐标系[:是]?(?=epsg)", "", raw).replace("、", ",").replace(";", ",")
    raw, missing = uncertain_basis(raw)
    raw = re.sub(rf"(?:共同)?(?:{HEIGHT})(?:均为|为|采用|使用)(?=(?:{DATUM}))", "", raw)
    raw = re.sub(r"(?:源和参考点的)?(?:共同|平面)?投影均?(?:采用|为|使用)(?=epsg)", "", raw)
    codes = re.findall(CODE, raw)
    datums = re.findall(DATUM, raw)
    # A height datum's year is not another projection candidate.
    without_height = re.sub(DATUM, "", raw)
    if (
        "独立高程" in without_height
        or ("epsg" in missing and bool(codes))
        or ("datum" in missing and bool(datums))
        or len(codes) > 1
        or len(datums) > 1
        or has_alternative(without_height)
        or has_competing_code(without_height)
    ):
        raise Issue("survey_references")
    rest = re.sub(CODE, "", raw)
    rest = re.sub(DATUM, "", rest)
    if not DISTRIBUTION.fullmatch(rest.strip(",")):
        if re.sub(WORDS, "", rest):
            raise Issue("scope")
        if "四参数" not in raw and not re.search("误差|残差|精度|rmse|均方根", raw):
            raise Issue("scope")
    q: Json = {}
    if codes:
        code = int(codes[0])
        if to_geo(code) == code or code == 3857:
            raise Issue("survey_extent")
        q["epsg"] = code
    if datums:
        q["datum"] = "1985 国家高程基准" if datums[0].startswith("1985") else datums[0]
    return q
