"""Explicit input CRS and calculation plane in a parcel buffer request."""

import re

from sa_crs.plane import require_transform, to_geo
from sa_crs.roles import VECTOR_EPSG, split_vector
from sa_spec import zh
from sa_spec.models import Issue, Json

from sa_agent import area_units
from sa_agent.distance import RAW_DISTANCE, normalize

DISTANCE = r"\d+(?:\.\d+)?米"
RADIUS_REVISION = re.compile(
    r"(?:请)?(?:帮我)?(?:再)?(?:(?:把|将)?(?:(?:刚才|当前|上次)的)?(?:缓冲(?:区)?的?)?半径)?"
    r"(?:修改为|调整为|调整到|改成|改为|改到|设为|设置为|换成)"
    rf"(?P<value>{RAW_DISTANCE}|\d+(?:\.\d+)?万米)"
    r"(?:,?(?:其他|其它|其余)(?:条件|参数)?(?:不变|保持不变))?"
    r"(?:,?(?:重新统计|重新计算|重算|再算一次|重新运行))?"
)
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
        if "source" in q:
            require_transform(q["source"], q["epsg"])
    if "source" not in q and "epsg" not in q and "area_unit" in q:
        if "radius" not in q:
            return "ask_grid", q
        q.pop("radiusChoices", None)
        return "buffer", q
    missing = next((key for key in ("source", "epsg", "radius") if key not in q), None)
    if missing:
        return "ask_grid", q
    q.pop("radiusChoices", None)
    return "buffer", q


def declared_buffer(text: str, old: Json) -> tuple[str, Json] | None:
    if ("export_uncovered" in old or "area_unit" in old) and (match := RADIUS_REVISION.fullmatch(text)):
        try:
            radius = normalize(match["value"])
        except ValueError as exc:
            raise Issue("number") from exc
        if not re.fullmatch(DISTANCE, radius):
            raise Issue("number")
        return "buffer", old | {"radius": float(radius[:-1])}
    if unit := area_units.revision(text):
        if "export_uncovered" not in old and "area_unit" not in old:
            raise Issue("area_context")
        return "buffer", old | {"area_unit": unit}
    if re.fullmatch(EXPORT, text) and "radius" in old:
        return "buffer", old | {"export_uncovered": True}
    previous = old.get("bufferRequest")
    if previous:
        q = dict(previous)
        role = VECTOR_EPSG.fullmatch(text)
        if role:
            if role["source"]:
                key = "source"
            elif role["target"]:
                key = "epsg"
            elif role["shared"] or ("source" in q) == ("epsg" in q):
                raise Issue("grid_roles")
            else:
                key = "source" if "source" not in q else "epsg"
            q[key] = int(role["code"])
            return _validate(q)
        if "epsg" in text and not re.search("缓冲|相交|周边|周围|覆盖面积", text):
            raise Issue("grid_roles")
        try:
            radius = normalize(text)
        except ValueError as exc:
            raise Issue("number") from exc
        if re.fullmatch(DISTANCE, radius):
            q["radius"] = float(radius[:-1])
            return _validate(q)
    if not re.search("缓冲|相交|周边|周围|覆盖面积", text):
        return None
    stripped, requested_unit = area_units.extract(text)
    if "epsg" not in text and not requested_unit:
        return None
    text = stripped
    sites = set(re.findall(SITE, text))
    if len(sites) > 1:
        raise Issue("scope")
    site = next(iter(sites), "")
    q = {"title": (site + zh.GRID_TITLE), "unit": "m", "side": "all"}
    if site:
        q["site_label"] = site
    scanned = split_vector(text)
    if scanned is None:
        raise Issue("grid_roles")
    remainder, items = scanned
    if len(items) > 1 and any(item.role in (None, "shared") for item in items):
        raise Issue("grid_roles")
    for item in items:
        code = item.code
        shared = item.role == "shared" or (item.role is None and code != 3857 and to_geo(code) != code)
        keys = ("source", "epsg") if shared else ("epsg",) if item.role == "epsg" else ("source",)
        if len(keys) == 2:
            q["shared_crs"] = True
        for key in keys:
            if key in q:
                raise Issue("target_conflict")
            q[key] = code
    if "source" not in q and "epsg" not in q and ("epsg" in text or not requested_unit):
        raise Issue("crs")
    rest = remainder.replace(" ", "")
    rest, exports = re.subn(EXPORT, "", rest)
    rest, csv = re.subn(r"csv点(?:表|位|坐标)", "", rest)
    if exports > 1 or csv > 1:
        raise Issue("scope")
    if exports:
        q["export_uncovered"] = True
    if csv:
        q["sites_format"] = "csv"
    if requested_unit:
        q["area_unit"] = requested_unit
    try:
        rest = normalize(rest)
    except ValueError as exc:
        raise Issue("number") from exc
    residual = re.sub(WORDS, "", rest)
    if re.fullmatch(DISTANCE, residual):
        q["radius"] = float(residual[:-1])
    elif re.fullmatch(rf"{DISTANCE}或{DISTANCE}", residual):
        q["radiusChoices"] = [re.sub(r"\.0+(?=米$)", "", v) for v in residual.split("或")]
    elif residual and not re.fullmatch(r"\d+(?:\.\d+)?", residual):
        raise Issue("scope")
    return _validate(q)
