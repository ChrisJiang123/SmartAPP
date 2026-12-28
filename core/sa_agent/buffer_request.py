"""Explicit input CRS and calculation plane in a parcel buffer request."""

import re

from sa_crs.plane import to_geo
from sa_spec import zh
from sa_spec.models import Issue, Json

from sa_agent.distance import normalize

ROLE = r"(?:(源|输入|目标|计算|同用|按)(?:投影|坐标系)?)?epsg:?(\d{4,5})(?!\d)"
UNITS = r"(?:面积按|按|以)(平方公里|平方米|公顷|亩|ha)(?:为单位|显示|输出|统计)"
DISTANCE = r"\d+(?:\.\d+)?米"
EXPORT = r"(?:导出|输出)(?:地块)?未覆盖(?:面|区域)(?:图层)?"
SITE = r"消防站|道路|水源|学校|车站|水井|站点|村道|河流|水渠|商店|公园|小区"
WORDS = (
    rf"{SITE}|先|再|读取|转为|将|叠加|合并|重叠区域|按地块|按|后|汇总|、|逐|以|为中心|给|围着|两侧|附近|半径|缓冲区?|周围|周边|地块|相交|覆盖|"
    r"面积|统计|距离|用|的|我|做个?|帮|求|对|把|与|并|和|算|一下|内|,|。"
)


def _validate(q: Json) -> tuple[str, Json]:
    if "source" in q:
        to_geo(q["source"])
    if "epsg" in q:
        if to_geo(q["epsg"]) == q["epsg"]:
            raise Issue("metric_required")
        if "source" in q and to_geo(q["source"]) != to_geo(q["epsg"]):
            raise Issue("datum")
    missing = next((key for key in ("source", "epsg", "radius") if key not in q), None)
    if missing:
        return "ask_grid", q
    return "buffer", q


def declared_buffer(text: str, old: Json) -> tuple[str, Json] | None:
    if re.fullmatch(EXPORT, text) and "radius" in old:
        return "buffer", old | {"export_uncovered": True}
    previous = old.get("bufferRequest")
    if previous:
        q = dict(previous)
        role = re.fullmatch(ROLE, text)
        if role:
            if role[1] in ("源", "输入"):
                key = "source"
            elif role[1] in ("计算", "目标"):
                key = "epsg"
            elif role[1] or ("source" in q) == ("epsg" in q):
                raise Issue("crs")
            else:
                key = "source" if "source" not in q else "epsg"
            q[key] = int(role[2])
            return _validate(q)
        try:
            radius = normalize(text)
        except ValueError as exc:
            raise Issue("number") from exc
        if re.fullmatch(DISTANCE, radius):
            q["radius"] = float(radius[:-1])
            return _validate(q)
    if "epsg" not in text or not re.search("缓冲|相交|周边|周围|覆盖面积", text):
        return None
    sites = set(re.findall(SITE, text))
    if len(sites) > 1:
        raise Issue("scope")
    site = next(iter(sites), "")
    q = {"title": (site + zh.GRID_TITLE), "unit": "m", "side": "all"}
    if site:
        q["site_label"] = site
    for m in re.finditer(ROLE, text):
        label, code = m[1], int(m[2])
        shared = label in ("同用", "按") or (label is None and code != 3857 and to_geo(code) != code)
        keys = ("source", "epsg") if shared else ("epsg",) if label in ("计算", "目标") else ("source",)
        if len(keys) == 2:
            q["shared_crs"] = True
        for key in keys:
            if key in q:
                raise Issue("target_conflict")
            q[key] = code
    if "source" not in q and "epsg" not in q:
        raise Issue("crs")
    rest = re.sub(ROLE, "", text)
    rest, exports = re.subn(EXPORT, "", rest)
    rest, csv = re.subn(r"csv点(?:表|位|坐标)", "", rest)
    if exports > 1 or csv > 1:
        raise Issue("scope")
    if exports:
        q["export_uncovered"] = True
    if csv:
        q["sites_format"] = "csv"
    units = re.findall(UNITS, rest)
    if len(units) > 1:
        raise Issue("scope")
    if units:
        q["area_unit"] = "公顷" if units[0] == "ha" else units[0]
    try:
        rest = normalize(re.sub(UNITS, "", rest))
    except ValueError as exc:
        raise Issue("number") from exc
    residual = re.sub(WORDS, "", rest)
    if re.fullmatch(DISTANCE, residual):
        q["radius"] = float(residual[:-1])
    elif residual and not re.fullmatch(rf"\d+(?:\.\d+)?|{DISTANCE}或{DISTANCE}", residual):
        raise Issue("scope")
    return _validate(q)
