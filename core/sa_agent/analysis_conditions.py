"""Check full metric clauses before extracting individual numbers."""

import re

from sa_spec import zh
from sa_spec.models import DetailedIssue

_BOTH = re.compile(r"(?:增加和减少|减少和增加)都按绝对差统计")
_VALID = re.compile(
    r"(?:无效像元不计入变化面积|不把无效像元计入变化面积|不计入无效像元|只统计共同有效像元|列出无效像元数)"
)
_ONE_WAY = re.compile(
    r"(?:只|仅|单独)?(?:保留|看|统计|计算|算)(?:数值)?(上升|下降|增加|减少|降低|正向|负向)"
)
_NODATA = re.compile(r"(无效像元|无效像素|无效值|nodata)")
_AREA = re.compile(r"椭球面积|椭球面|测地线面积")
_SKIP = re.compile(r"别算|不再统计|不算|省略|别统计")
_PARCEL_BALANCE = re.compile(
    r"(?:按|逐)地块(?:分别)?(?:统计|计算)已?覆盖(?:面积)?(?:和|与)未覆盖面积"
    r"|(?:按|逐)地块(?:统计|计算)未覆盖面积"
    r"|(?:并|再)?核对地块(?:以)?外的?缓冲区?面积"
)


def change_terms(raw: str) -> str:
    if not re.search(r"两期|双时相|双期", raw):
        return raw
    direction = invalid = None
    rest = []
    for clause in raw.split(","):
        if _BOTH.fullmatch(clause) or _VALID.fullmatch(clause):
            continue
        if match := _ONE_WAY.search(clause):
            direction = match[1]
        if match := _NODATA.search(clause):
            invalid = match[1]
        rest.append(clause)
    issues = []
    if direction:
        issues.append(zh.CHANGE_DIRECTION_ONLY.format(term=direction))
    if invalid:
        issues.append(zh.CHANGE_INVALID_INCLUDED.format(term=invalid))
    if issues:
        raise DetailedIssue("scope", "".join(issues))
    return ",".join(rest)


def buffer_terms(raw: str) -> str:
    if "缓冲" not in raw:
        return raw
    if surface := _AREA.search(raw):
        raise DetailedIssue("scope", zh.BUFFER_SURFACE.format(term=surface[0]))
    for clause in raw.split(","):
        if "面积" in clause and (omit := _SKIP.search(clause)):
            raise DetailedIssue("scope", zh.BUFFER_REQUIRE_AREAS.format(term=omit[0]))
    # Both ledgers are always produced. Only accept complete clauses, and keep
    # the requested operation separate from the words in an area description.
    clauses = [
        c
        for c in raw.split(",")
        if c not in {"分别计算覆盖面积和未覆盖面积", "按平面面积计算"}
        and not _PARCEL_BALANCE.fullmatch(c)
    ]
    remaining = ",".join(clauses)
    return remaining if "缓冲" in remaining else raw
