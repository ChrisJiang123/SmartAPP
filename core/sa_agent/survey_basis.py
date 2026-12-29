"""Read explicit common survey references before any point table is opened."""

import re
import unicodedata

from sa_crs.roles import has_alternative, has_competing_code
from sa_spec import zh
from sa_spec.models import DetailedIssue, Issue, Json
from sa_spec.phrases import fragments
from sa_spec.survey_phrases import DATUM

CODE = r"epsg:?([1-9][0-9]{3,4})(?!\d)"
UNVERIFIED = r"不详|未知|待核实|未标注|未说明|待确认|未提供|不清楚|不知道|不确定|待核对|未核实|暂未确认|没提供|未填写|没核对"
REFERENCE = r"(?:共同|平面)?(?:投影(?:编号)?|坐标系|epsg(?:编号)?)"
HEIGHT = r"高程基准|垂直基准|高程系统"
MISSING = re.compile(
    rf"(?P<both>{REFERENCE}(?:和|与|,)(?:{HEIGHT})(?:均|都)?(?:{UNVERIFIED}))"
    rf"|(?P<epsg>不知道(?:点表的)?坐标系|{REFERENCE}(?::|也|都)?(?:{UNVERIFIED})"
    rf"|{REFERENCE}(?:由)?(?:你|您)(?:来)?(?:决定|定|选)|{REFERENCE}先随意选)"
    rf"|(?P<datum>(?:{HEIGHT})(?::|也|都)?(?:{UNVERIFIED}))"
)


class Clarification(Issue):
    def __init__(self, question: Json):
        super().__init__("survey_references")
        self.issues = [question]


def question(text: str) -> Json | None:
    raw, offsets = fragments(text)
    parts: list[str | Json] = []
    missing: set[str] = set()
    start = 0
    for match in MISSING.finditer(raw.replace("、", ",").replace(";", ",")):
        fields = ["epsg", "datum"] if match["both"] else ["epsg"] if match["epsg"] else ["datum"]
        if missing.intersection(fields):
            raise Issue("survey_references")
        missing.update(fields)
        span = text[start : offsets[match.start()]]
        if span:
            parts.extend(part for part in re.split(r"([，,；;。、])", span) if part)
        parts.append({"fields": fields})
        start = offsets[match.end() - 1] + 1
    if not missing:
        return None
    if text[start:]:
        tail = re.split(r"([，,；;。、])", text[start:])
        parts.extend(tail[1:] if not tail[0] else tail)
    return {"parts": parts, "missing": [key for key in ("epsg", "datum") if key in missing]}


def uncertain_basis(text: str) -> tuple[str, set[str]]:
    raw = fragments(text)[0].replace("、", ",").replace(";", ",")
    issue = question(text)
    return MISSING.sub(",", raw).replace("。", ","), set(issue["missing"]) if issue else set()


def projection(text: str) -> tuple[str, dict[str, int]]:
    if issue := question(text):
        raise Clarification(issue)
    original = unicodedata.normalize("NFKC", text)
    aligned = re.sub(r"(?<=\d)\s+(?=1985\s*国家高程基准)", ",", original)
    if re.search(r"\d\s+\d", aligned):
        raise Issue("split_code")
    raw = fragments(aligned)[0]
    stripped = re.sub(DATUM, "", raw)
    codes = re.findall(CODE, raw)
    if has_alternative(stripped):
        raise DetailedIssue("survey_references", zh.SHARED_PROJECTION_CHOICE)
    if (
        len(codes) > 1
        or "epsg" in re.sub(CODE, "", raw)
        or has_competing_code(stripped)
        or "地方坐标系" in raw
    ):
        raise Issue("survey_references")
    return re.sub(CODE, ",", raw), {"epsg": int(codes[0])} if codes else {}


def height(text: str) -> str | None:
    raw = fragments(text)[0]
    datums = re.findall(DATUM, raw)
    remainder = re.sub(DATUM, "", raw)
    if len(datums) > 1 or re.search(
        "独立高程|高程转换|不一致|大地高|正常高|椭球|相对高程|黄海", remainder
    ):
        raise Issue("survey_references")
    if not datums:
        if re.search(HEIGHT, raw):
            raise Issue("survey_references")
        return None
    return "1985 国家高程基准" if datums[0].startswith("1985") else datums[0]
