import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal

from sa_crs.plane import vector_base
from sa_crs.roles import split_vector
from sa_spec import zh
from sa_spec.models import Issue, Json, checked_radius
from sa_spec.phrases import SITE, fragments

from sa_agent.area_units import UNIT_PATTERN
from sa_agent.buffer_request import declared_buffer, export_revision
from sa_agent.change import change_request, inspection_request, validity_focus
from sa_agent.coordinates import coordinate_request, custom_request
from sa_agent.distance import RAW_DISTANCE, normalize
from sa_agent.point_request import (
    incomplete_coordinate,
    incomplete_residual,
    incomplete_zone,
    parcel_request,
    point_request,
)
from sa_agent.spatial_request import spatial_request
from sa_agent.survey_request import survey_request
from sa_agent.vegetation import vegetation


@dataclass(frozen=True)
class Intent:
    action: str
    query: Json
    example: bool = False
    defaulted: bool = False
    options: tuple[str, ...] = ()
    buffer_zip: bool = False
    validity: bool = False
    clarify_parcel: bool = False


def direction_options(text: str) -> list[str]:
    """Complete missing EPSG roles without changing other words or choosing a direction."""
    raw, offsets = fragments(text)
    pair = split_vector(raw)
    if not pair or len(pair[1]) != 2:
        return []
    a, b = pair[1]
    if a.code == b.code or (a.role and b.role) or raw[a.end : b.start] not in {",", "、", "与", "和"}:
        return []
    choices = []
    for source, target in ((a, b), (b, a)):
        if source.role not in (None, "source") or target.role not in (None, "epsg"):
            continue
        candidate = text
        for item in (b, a):
            if item.role is None:
                label = zh.SOURCE_ROLE if item is source else zh.PLANE_ROLE
                i = offsets[item.start]
                candidate = candidate[:i] + label + candidate[i:]
        if len(candidate) > 2000:
            continue
        try:
            intent = parse(candidate, None, True)
        except Issue:
            continue
        if (
            intent.action in {"buffer", "ask_grid"}
            and intent.query.get("source") == source.code
            and intent.query.get("epsg") == target.code
        ):
            choices.append(candidate)
    return choices


def lineage_request(text: str) -> Intent | None:
    if (shape := parcel_request(text)) is not None:
        return Intent("parcel_lookup", shape)
    if (params := point_request(text)) is not None:
        return Intent("point_lookup", params)
    raw = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).strip("。！？!?")
    bundle = r"(?:第([1-9][0-9]{0,17})版的?)?(?:缓冲区?结果|地块覆盖包|缓冲区成果包|地块覆盖成果包)"
    split_bundle = re.fullmatch(r"(?:请|帮我)?(?:导出|下载|打包)" + bundle, raw) or re.fullmatch(
        r"(?:请|帮我)?把" + bundle + "打包", raw
    )
    if split_bundle:
        if re.search(r"[0-9]\s+[0-9]", unicodedata.normalize("NFKC", text)):
            raise Issue("params")
        return Intent(
            "lineage",
            {"bufferBundle": True, "version": int(split_bundle[1]) if split_bundle[1] else None},
        )
    vegetation_bundle = re.fullmatch(
        r"(?:请|帮我)?(?:打包|导出|下载)(?:第([1-9][0-9]{0,17})版的?)?(?:植被指数|ndvi)(?:统计包|成果包|压缩包)?",
        raw.lower(),
    )
    if vegetation_bundle:
        return Intent(
            "lineage",
            {"ndviBundle": True, "version": int(vegetation_bundle[1]) if vegetation_bundle[1] else None},
        )
    request = re.fullmatch(
        r"(?:请|帮我)?(?:导出|下载|打包)(?:第([1-9][0-9]{0,17})版的?)?(?:检查点成果包|测绘检查包|平面四参数包|四参数结果)",
        raw,
    )
    if request or re.fullmatch(r"(?:请|帮我)?把(?:四参数结果|检查点成果)打包", raw):
        return Intent(
            "lineage",
            {"surveyBundle": True, "version": int(request[1]) if request and request[1] else None},
        )
    if re.fullmatch(
        r"(?:请|帮我)?(?:检查|核对|验证)(?:一下)?(?:本次|此次|这次|当前)?对话(?:的?(?:数据|完整性))?",
        raw,
    ):
        return Intent("audit", {})
    if re.fullmatch(
        r"(?:请|帮我)?(?:查看|显示|看看|列出)?(?:本次对话的?)?(?:全部版本|所有版本|版本树|版本关系|版本分支)",
        raw,
    ):
        return Intent("lineage", {"branches": True})
    match = re.fullmatch(
        r"(?:请|帮我)?(?:查看|看看|追溯|查一下|显示)?(?:第([1-9][0-9]{0,17})版|这张图|当前版本|这个成果|这版|这份成果|成果|地图|数据)?"
        r"(?:的)?(?:来源|数据来源|血缘|是怎么来的|怎么来的|用了哪些数据|用了哪些文件|修改记录|计算历史)",
        raw,
    )
    if match:
        return Intent("lineage", {"version": int(match[1])} if match[1] else {})
    if re.fullmatch(r"(?:请)?追溯(?:当前版本|这版|这张图|这个成果)", raw):
        return Intent("lineage", {})
    return None


def check_number_spacing(clean: str, raw: str) -> None:
    # Datum, strip width and elevation year are different fields even without punctuation.
    checked = re.sub(r"(?<=2000)\s+(?=[36]\s*度)", ",", clean)
    checked = re.sub(r"(?<=\d)\s+(?=1985\s*国家高程基准)", ",", checked)
    if not re.search(r"[\d.]\s+[\d.]", checked):
        return
    if re.search(r"epsg\s*:?\s*\d+\s+\d", checked, re.IGNORECASE):
        raise Issue("split_code")
    if re.search("自定义|加常数|比例因子|抵偿", raw):
        raise Issue("custom_params")
    if re.search("半径|缓冲|公里|千米|米", raw):
        raise Issue("number")
    raise Issue("split_number")


def summary_request(text: str) -> Intent | None:
    raw = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).lower().strip("。！？!?")
    if re.fullmatch(
        r"(?:帮我|请)?(?:看看(?:这个)?(?:压缩包|zip)里有什么|列出(?:压缩包|zip)里的数据|(?:压缩包|zip)里有哪些文件)",
        raw,
    ):
        return Intent("summary", {"archiveOnly": True})
    if re.fullmatch(r"(?:帮我|请)?(?:概括(?:一下)?这批文件|数据摘要|这些文件里有什么)", raw):
        return Intent("summary", {})
    return None


def revise_preflight(raw: str, previous: Json) -> Intent | None:
    if "epsg" not in raw:
        return None
    declaration = re.sub(r"^(?:换成|改用|改成)", "", raw)
    if not re.match(r"^(?:源|输入|计算投影|计算坐标系|目标|epsg)", declaration):
        return None
    scanned = split_vector(declaration)
    if not scanned or scanned[0].strip() or len(scanned[1]) != 1:
        if re.fullmatch(r"[^,]*epsg:?[0-9]{4,6}(?:或[^,]+)?", declaration):
            raise Issue("grid_roles")
        return None
    item = scanned[1][0]
    if item.role not in ("source", "epsg"):
        raise Issue("grid_roles")
    vector_base(item.code)
    saved = previous["checkedVector"]
    if not isinstance(saved, dict) or saved.get("action") not in ("check", "parcel_check"):
        raise Issue("integrity")
    params = saved.get("query")
    if not isinstance(params, dict) or not params.get("source") or set(params) - {"source", "epsg"}:
        raise Issue("integrity")
    return Intent(saved["action"], params | {item.role: item.code})


def vector_preflight(raw: str) -> Intent | None:
    if "epsg" not in raw:
        return None
    parts = raw.split(",")
    checks = [
        p
        for p in parts
        if re.fullmatch(
            r"(?:请|帮我)?(?:检查|核对|预检)(?:一下)?(?:这份|这批|这些)?(?:数据|图层|地块|地块边界)?", p
        )
    ]
    if not checks:
        return None
    if len(checks) != 1:
        raise Issue("scope")
    parts.remove(checks[0])
    fields: Json = {}
    for part in parts:
        result = split_vector(part)
        if not result or result[0].strip() or len(result[1]) != 1:
            raise Issue("grid_roles")
        item = result[1][0]
        if item.role not in ("source", "epsg") or item.role in fields:
            raise Issue("grid_roles")
        vector_base(item.code)
        fields[item.role] = item.code
    if "source" not in fields:
        raise Issue("grid_roles")
    return Intent("parcel_check" if "地块" in checks[0] else "check", fields)


def parse(text: str, previous: Json | None, has_files: bool = False) -> Intent:
    clean = unicodedata.normalize("NFKC", text).strip().strip("。！？!?")
    raw = re.sub(r"\s+", "", clean).lower()
    title = re.fullmatch(
        r"(?:把|将)?(?:刚才那张图的?|这张图的?|地图的?|图的?)?(?:标题|图名|名字|名称)\s*(?:改成|设为|换成|改为|叫|改叫|改一下为)\s*(.+)",
        clean,
    )
    if title:
        if has_files:
            raise Issue("rename_files")
        old = previous or {}
        if not old or old.get("needMeridian"):
            raise Issue("missing")
        return Intent("rename", old | {"title": title[1].strip('“”‘’「」" ')})
    if (shape := parcel_request(text)) is not None:
        if has_files:
            raise Issue("parcel_inputs")
        return Intent("parcel_lookup", shape)
    # Only a quoted identifier can be a length in a measurement question.
    if re.search(
        rf"(?:编号(?:为|是){RAW_DISTANCE}的(?:地块|宗地)|(?:地块|宗地)编号(?:为|是){RAW_DISTANCE})",
        raw,
    ):
        raise Issue("parcel_or_radius")
    if re.search(rf"{RAW_DISTANCE}号(?:地块|宗地)", raw):
        raise Issue("parcel_or_radius")
    if re.search(
        rf"(?:地块|宗地)(?:编号)?[:：]?{RAW_DISTANCE}的?"
        rf"(?:编号|(?:整块|地块|变化|未覆盖|已覆盖|覆盖)?面积|距离|(?:距|离)(?:{SITE})"
        rf"|变化率|(?:变化|有效|增加|减少|未变|不变|没有变化)的?像元|"
        rf"(?:内|里)?(?:一共|共)?(?:有?(?:几|多少)个?)?总?像元|"
        rf"(?:仅?(?:前期|后期)|两期(?:均|都)?)?(?:无效|缺测)的?像元|(?:缓冲区)?覆盖(?:率|比例)|被?覆盖了(?:百分之)?多少|有?多大|有?多少(?:{UNIT_PATTERN.pattern}))",
        raw,
    ):
        raise Issue("parcel_or_radius")
    if re.match(
        r"^(?:请|帮我)?(?:在图上)?(?:定位|找到|找一下|查找|标出)(?:第\d+版的?)?(?:地块|宗地)", raw
    ):
        raise Issue("parcel_format")
    if incomplete_zone(text):
        if re.search(r"(?:无效|缺测)的?像元", raw):
            raise Issue("zone_invalid_question")
        raise Issue("zone_question")
    if (lookup := point_request(text)) is not None:
        if has_files:
            raise Issue("point_inputs")
        return Intent("point_lookup", lookup)
    if incomplete_residual(text):
        raise Issue("point_residual")
    if incomplete_coordinate(text):
        raise Issue("point_coordinate")
    if re.match(r"^(?:请|帮我)?(?:在图上)?(?:定位|找到|找一下|查找)(?:第\d+版的?)?(?:测点|点号)", raw):
        raise Issue("point_format")
    if "检查点" in raw and "残差" in raw and "最大" in raw and not has_files:
        raise Issue("point_metric")
    check_number_spacing(clean, raw)
    if preflight := vector_preflight(raw):
        return preflight
    if previous and "checkedVector" in previous and not has_files:
        if changed := revise_preflight(raw, previous):
            return changed
        previous = None
    if re.fullmatch(
        r"(?:请|帮我)?(?:识别|检查|查看|核对|看看)(?:一下)?(?:这份|这张|这景)?(?:影像的?)?(?:波段|红光和近红外)(?:层号)?",
        raw,
    ):
        return Intent("bands", {})
    if re.fullmatch(
        r"(?:请|帮我)?(?:识别|查找|核对)?b04(?:、|和|,|与)b08(?:分别)?(?:在第几层|在哪一层|的层号)?", raw
    ):
        return Intent("bands", {"named_pair": True})
    if re.fullmatch(
        r"(?:请|帮我)?(?:推荐(?:一下)?(?:一个|合适的)?(?:投影|坐标系)|"
        r"(?:这批点|这些点|这份点表|这个项目|[一-鿿]{2,8}(?:地区|市|县|区)?)?"
        r"(?:适合|适合用|用|应该用|该用|选)(?:什么|哪个|哪种)(?:投影|坐标系))[?。]?",
        raw,
    ):
        return Intent("recommend", {})
    catalog = re.fullmatch(
        r"(?:请|帮我)?(?:核对|查看|列出|检查)(?:一下)?(?:geopackage|gpkg)的?图层(?:目录)?"
        r"(?:,?(?:源(?:坐标系)?|坐标系)epsg:?([1-9][0-9]{3,4}))?",
        raw,
    )
    if catalog:
        if re.search(r"\d\s+\d", clean):
            raise Issue("number")
        return Intent("catalog", {"source": int(catalog[1])} if catalog[1] else {})
    if report := summary_request(clean):
        return report
    if request := inspection_request(clean, None if has_files else previous):
        return Intent("inspect_pair", request)
    if change := change_request(raw, None if has_files else previous):
        focus = validity_focus(raw, None if has_files else previous)
        if "band" not in change or "threshold" not in change:
            return Intent("ask_change", change, validity=focus)
        if change.pop("needParcelSource", False):
            clarify = change.pop("clarifyParcel", False)
            return Intent("ask_zonal", change, clarify_parcel=clarify)
        return Intent("change", change, validity=focus)
    if trace_request := lineage_request(text):
        return trace_request
    if vegetation_request := vegetation(raw):
        return Intent(*vegetation_request)
    if spatial := spatial_request(raw, None if has_files else previous):
        return Intent(*spatial)
    survey = survey_request(clean)
    if survey is not None:
        return Intent("survey", survey)
    if re.fullmatch(
        r"(?:请|帮我)?(?:(?:检查|核对|预检)(?:一下)?(?:这批|这些|这份)?地块(?:的?边界|的?编号)?|(?:这些|这批)?地块(?:有没有|是否)重叠)[?。]?",
        raw,
    ):
        return Intent("parcel_check", {})
    if re.fullmatch(
        r"(?:帮我|请)?(?:(?:这份数据|这张影像|这景影像)有什么问题|检查(?:一下)?(?:这份数据|(?:这张|这景)?影像)|影像体检|数据体检|检查数据|预检|看看数据有没有问题|数据检查|(?:查看|列出|检查)图层(?:目录)?|有哪些图层)",
        raw,
    ):
        return Intent("check", {})
    redo = re.fullmatch("重做|恢复上一操作|取消撤销|恢复刚才的修改", raw)
    undo = re.fullmatch(
        r"(?:不对[,。]?)?请?(?:帮我)?再?"
        r"(?:撤[回销](?:上一步|(?:刚才|上次|上一条|上一步)的?修改)?"
        r"|(?:回到|退回|恢复到)?上一版|退回去?)[.]?",
        raw,
    )
    if redo or undo:
        if has_files:
            raise Issue("history_files")
        return Intent("redo" if redo else "undo", {})
    if re.search("撤销|撤回|重做", raw):
        raise Issue("scope")
    sample = bool(re.search("示例|样例|演示数据", raw))
    if sample and has_files:
        raise Issue("scope")
    old = {} if sample or has_files else (previous or {})
    if local := custom_request(clean, old):
        return Intent("custom", local)
    if re.search(r"[\d.]\s+[\d.]", clean) and re.search(r"(?:半径|缓冲|改成|改到|改为|调整|换成)", raw):
        raise Issue("number")
    if corrected := export_revision(raw, old):
        return Intent("buffer", corrected, buffer_zip=True)
    if explicit := declared_buffer(raw, old):
        action, params = explicit
        options = tuple(params.pop("radiusChoices", []))
        delegated = "radius" in params and bool(re.search(r"你(?:来)?定", raw))
        return Intent(action, params, defaulted=delegated, options=options)
    if old.get("bufferRequest"):
        raise Issue("number")
    command = coordinate_request(raw, old)
    if command:
        return Intent(*command)
    if (
        "central" in old
        or "target" in old
        or old.get("needMeridian")
        or "meridian" in old
        or "red_band" in old
        or "datum" in old
        or "threshold" in old
    ):
        old = {}
    if re.search(
        "不要|不算|以外|之外|超过|不少于|以北|以南|北边|南边|面积大|面积小|公顷|删除|删掉|标题|平方|以[上下]|[-−负]|[0-9]e[+0-9]",
        raw,
    ):
        raise Issue("scope")
    try:
        normalized = normalize(raw)
    except ValueError as exc:
        raise Issue("number") from exc
    numbers = re.findall(r"\d+(?:\.\d+)?米", normalized)
    if numbers and "你定" in raw:
        raise Issue("radius_conflict")
    if len(numbers) > 1 or re.search(r"[\d.]", re.sub(r"\d+(?:\.\d+)?米", "", normalized)):
        raise Issue("number")
    sides = [
        side
        for key, side in (("东", "east"), ("西", "west"), ("全部|所有|两边|不限", "all"))
        if re.search(key, raw)
    ]
    if len(sides) > 1:
        raise Issue("scope")
    buffer = bool(re.search("缓冲区?|覆盖面积", raw))
    sites = set(re.findall(SITE, raw))
    if len(sites) > 1:
        raise Issue("scope")
    target = next(iter(sites), old.get("site_label"))
    if old.get("site_label") and old["site_label"] != target:
        raise Issue("site_conflict")
    subject: Json = {"site_label": target} if target else {}
    # Preserve the original water search's input contract. It checks the
    # actual reference file and flags conflicting names in the preview.
    if target == zh.WATER_SITE and not buffer and "export_uncovered" not in old:
        subject = {}
    if not (buffer or numbers or sides or sample or re.search(r"水源|河流|河边|地块|附近|你定", raw)):
        raise Issue("unknown")
    # A short direction-only edit applies to an existing distance query.
    # Keep the full phrase anchored, so extra filters are never discarded.
    if "radius" in old and re.fullmatch(r"请?只看[东西][边侧](?:的?地块|那片)?", normalized):
        normalized = normalized.replace("只看", "只算", 1)
    # Never execute a partially understood filter or a second, unparsed action.
    residual = re.sub(
        rf"{SITE}|\d+(?:\.\d+)?米|我要那个|我要|缓冲区?|覆盖面积|请|帮我|找出|查找|看看|查询|查一下|查|哪些|所有|有|地块|田块|河边|周边|周围|附近|距离|离|距|以内|内|范围|的|和|选出|统计|面积|共|多少|多远|是多少|是|在|给我|一共|出图|画图|用|示例|样例|演示|数据|试试|换成|改成|改为|半径|调到|调整为|设为|只|算|东|西|边|侧|那片|这片|等等|等一下|全部|所有|两边|不限|你定|再|重新|做|一遍|一下|一下子|分析|[,、:。?！!]",
        "",
        normalized,
    )
    if residual:
        raise Issue("unknown")
    default = not numbers and (sample or "你定" in raw)
    if not (numbers or default or old.get("radius")):
        return Intent("ask_buffer" if buffer else "ask", subject)
    radius = checked_radius(Decimal(numbers[0][:-1])) if numbers else 500 if default else old["radius"]
    if (
        "sites_format" in old
        or "export_uncovered" in old
        or old.get("area_unit")
        or (old.get("epsg") and old.get("source"))
    ):
        return Intent(
            "buffer",
            old
            | subject
            | {
                "radius": radius,
                "side": sides[0] if sides else old["side"],
            },
        )
    return Intent(
        "buffer" if buffer else "query",
        {
            "radius": radius,
            "side": sides[0] if sides else old.get("side", "all"),
            "title": (
                (target or "") + zh.GRID_TITLE
                if buffer
                else old.get("title", zh.TITLE if sample else (target or "") + zh.NEAR_TITLE)
            ),
            **subject,
            "unit": "m",
        },
        sample,
        default,
    )
