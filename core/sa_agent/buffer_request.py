"""Explicit input CRS and calculation plane in a parcel buffer request."""

import re

from sa_crs.plane import VECTOR_MERCATOR, require_transform, vector_base
from sa_crs.roles import has_alternative, split_vector
from sa_spec import zh
from sa_spec.buffer_preset import BUFFER_PRESET, REQUEST_PRESET
from sa_spec.models import Issue, Json
from sa_spec.phrases import SITE, VECTOR_EPSG, fragments

from sa_agent import area_units, radius_request
from sa_agent.analysis_conditions import buffer_terms
from sa_agent.distance import RAW_DISTANCE, normalize
from sa_agent.revision import PACKAGE, RADIUS_REVISION, RadiusChange, parse_change, parse_radius_change

DISTANCE = r"\d+(?:\.\d+)?米"
EXPORT = (
    r"(?:导出|输出|生成)(?:地块)?(?P<which>未覆盖|已?覆盖)(?:面(?!积)|区域)(?:图层)?(?:geopackage|gpkg)?"
)
WORDS = (
    rf"{SITE}|先|再|读取|转为|将|叠加|合并|重叠区域|按地块|按|后|汇总|、|逐|以|为中心|给|围着|两侧|附近|半径|缓冲区?|周围|周边|地块|相交|覆盖|"
    r"面积|统计|距离|用|的|我|做个?|帮|求|对|把|与|并|和|算|一下|内|,|。"
)


def _validate(q: Json) -> tuple[str, Json]:
    if "source" in q:
        vector_base(q["source"])
    if "epsg" in q:
        if vector_base(q["epsg"]) == q["epsg"]:
            raise Issue("metric_required")
        if "source" in q and vector_base(q["source"]) != vector_base(q["epsg"]):
            raise Issue("datum")
        if "source" in q:
            require_transform(q["source"], q["epsg"])
    if "source" not in q and "epsg" not in q:
        if "radius" not in q:
            return "ask_grid", q
        q.pop("radiusChoices", None)
        return "buffer", q
    missing = next((key for key in ("source", "epsg", "radius") if key not in q), None)
    if missing:
        return "ask_grid", q
    q.pop("radiusChoices", None)
    return "buffer", q


def export_revision(text: str, old: Json) -> Json | None:
    """Only an explicit revision of the active buffer may prepare a ZIP in the same turn."""
    if "export_uncovered" not in old:
        return None
    export = PACKAGE.search(text)
    if not export or not export.start():
        return None
    change = parse_change(text)
    if isinstance(change, RadiusChange):
        return old | {"radius": change.radius_m}
    return old | {"area_unit": change.unit}


def declared_buffer(text: str, old: Json) -> tuple[str, Json] | None:
    text = buffer_terms(text)
    # Reject a length bound to area before the general parser extracts a radius.
    if re.search(
        rf"面积(?:显示)?(?:单位)?(?:修改为|调整为|调整到|改成|改为|改到|设为|设置为|换成|调到|改用|用|为|是|:){RAW_DISTANCE}",
        text,
    ):
        raise Issue("area_length")
    if "export_uncovered" in old and re.fullmatch(RAW_DISTANCE, text):
        raise Issue("radius_target")
    if ("export_uncovered" in old or "area_unit" in old or "sites_format" in old) and (
        RADIUS_REVISION.fullmatch(text)
    ):
        return "buffer", old | {"radius": parse_radius_change(text).radius_m}
    if unit := area_units.revision(text):
        if "export_uncovered" not in old and "area_unit" not in old and "sites_format" not in old:
            raise Issue("area_context")
        return "buffer", old | {"area_unit": unit}
    if (export := re.fullmatch(EXPORT, text)) and "radius" in old:
        revised = {k: v for k, v in old.items() if k not in ("export_uncovered", "export_coverage")}
        revised["export_uncovered" if export["which"] == "未覆盖" else "export_coverage"] = True
        return "buffer", revised
    if re.search("缓冲|半径|覆盖面积", text) or "bufferRequest" in old or "export_uncovered" in old:
        if has_alternative(text):
            raise Issue("grid_roles")
        radius_request.check_declaration(text)
    previous = old.get("bufferRequest")
    if previous:
        q = dict(previous)
        if REQUEST_PRESET.fullmatch(text) or text == fragments(zh.PRESET_OPTION)[0]:
            if "radius" in q:
                raise Issue("radius_conflict")
            q["radius"] = BUFFER_PRESET
            return _validate(q)
        declaration = re.sub(r"^(?:改用|改成|换成)(?=源|输入|计算|目标)", "", text)
        role = VECTOR_EPSG.fullmatch(declaration)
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
            q["radius"] = float(radius_request.metres(text)[:-1])
            return _validate(q)
    if not re.search("缓冲|相交|周边|周围|覆盖面积", text) and not (
        "半径" in text and re.search(EXPORT, text)
    ):
        return None
    stripped, requested_unit = area_units.extract(text, whole_clause=True)
    if (
        "epsg" not in text
        and not requested_unit
        and not re.search(EXPORT, text)
        and not (
            re.search("缓冲|覆盖面积", text)
            and (
                re.search(r"你(?:来)?定", text)
                or radius_request.PAIR.search(text)
                or radius_request.BARE.search(text)
                or re.search(r"csv点(?:表|位|坐标)", text)
                or re.search("学校|医院|车站|消防站|道路|村道|公园|小区|商店", text)
            )
        )
    ):
        return None
    text = stripped
    # Keep lookup verbs local to a complete named buffer request.
    lookup = rf"(?:请|帮我)?(?:查一下|查询|查)((?:{SITE})(?:周边|周围|附近|半径)?{radius_request.LENGTH}缓冲区?)"
    if simple := re.fullmatch(lookup, text):
        text = simple[1]
    sites = set(re.findall(SITE, text))
    if len(sites) > 1:
        raise Issue("scope")
    site = next(iter(sites), "")
    q = {"title": (site + zh.GRID_TITLE), "unit": "m", "side": "all"}
    if site:
        q["site_label"] = site
    # A standalone datum is a constraint on the explicit EPSG declarations.
    # Keep a separator so removing it cannot join two quantities.
    marker = r"(?:^|(?<=[,、;]))(cgcs2000|wgs84)(?=$|[,、;])"
    declared = re.findall(marker, text)
    if len(declared) > 1:
        raise Issue("datum")
    scanned = split_vector(re.sub(marker, ",", text))
    if scanned is None:
        raise Issue("grid_roles")
    remainder, items = scanned
    if declared:
        if not items:
            raise Issue("grid_roles")
        datum = 4490 if declared[0] == "cgcs2000" else 4326
        if any(vector_base(item.code) != datum for item in items):
            raise Issue("datum")
    if len(items) > 1 and any(item.role in (None, "shared") for item in items):
        raise Issue("grid_roles")
    for item in items:
        code = item.code
        shared = item.role == "shared" or (
            item.role is None
            and code != 3857
            and code not in VECTOR_MERCATOR
            and vector_base(code) != code
        )
        keys = ("source", "epsg") if shared else ("epsg",) if item.role == "epsg" else ("source",)
        if len(keys) == 2:
            q["shared_crs"] = True
        for key in keys:
            if key in q:
                raise Issue("target_conflict")
            q[key] = code
    if "source" not in q and "epsg" not in q and "epsg" in text:
        raise Issue("crs")
    # split_vector marks deleted declarations with spaces. Boundaries must survive all
    # three substitutions, or an unrelated request can splice digits into a radius.
    rest = remainder.replace(" ", ",")
    export = re.search(EXPORT, rest)
    rest, exports = re.subn(EXPORT, ",", rest)
    rest, csv = re.subn(r"csv点(?:表|位|坐标)", ",", rest)
    if exports > 1 or csv > 1:
        raise Issue("scope")
    if export:
        q["export_uncovered" if export["which"] == "未覆盖" else "export_coverage"] = True
    if csv:
        q["sites_format"] = "csv"
    if requested_unit:
        q["area_unit"] = requested_unit
    # Work on complete spans before removing grammatical words. Stripping 和 or
    # punctuation first can silently join two numbers or swallow an extra condition.
    if re.search(r"你(?:来)?定", rest):
        rest, authorized = radius_request.delegation(rest)
        if authorized:
            q["radius"] = BUFFER_PRESET
        else:
            q["radiusChoices"] = [zh.PRESET_REPLY]
    pair = radius_request.PAIR.search(rest)
    bare = radius_request.BARE.search(rest)
    if pair:
        q["radiusChoices"] = radius_request.alternatives(pair.groups())
        rest = rest[: pair.start()] + rest[pair.end() :]
    elif bare:
        q["radiusChoices"] = radius_request.missing_unit(bare[1])
        rest = rest[: bare.start(1)] + rest[bare.end(1) :]
    else:
        matches = list(re.finditer(radius_request.LENGTH, rest))
        if len(matches) == 1:
            length = matches[0]
            q["radius"] = float(radius_request.metres(length[0])[:-1])
            rest = rest[: length.start()] + rest[length.end() :]
        elif matches:
            raise Issue("number")
    rest = re.sub(radius_request.TERM, "", rest)
    if re.sub(WORDS, "", rest):
        raise Issue(radius_request.residual_reason(rest))
    return _validate(q)
