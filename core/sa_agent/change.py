"""Parse the full scene comparison; unsupported spatial subsetting must not run."""

import re
from decimal import Decimal

from sa_crs.plane import require_zonal_projection
from sa_crs.roles import has_alternative
from sa_spec import zh
from sa_spec.models import PAIR_MAX, PAIR_MIN, DetailedIssue, Issue, Json
from sa_spec.phrases import BAND, LIMIT, PARCEL_CODE, PARCEL_CRS, PARCEL_REPLY

from sa_agent.analysis_conditions import change_terms

SCENE = (
    r"(?:前后两期|两期|双时相)(?:同网格|单波段|多波段)?(?:遥感)?"
    r"(?:影像|栅格|geotiff|片子)?(?:的)?"
)
PLAIN_COMPARISON = re.compile(
    r"^(?:请|帮我)?(?:看看|找出|看一下)?(?:这|前后)?两(?:张|幅|景)(?:图|影像|卫星图)哪里变了(?=,|$)"
)
ANALYSIS = (
    rf"(?:请)?(?:对|比较|比一比|对比|计算)?{SCENE}"
    r"(?:(?:做)?(?:绝对差)?(?:变化检测|变化分析|变化|差值|差异(?:有多少)?))?"
    r"|遥感影像变化面积计算"
)


UNASSIGNED_SOURCE = re.compile(r"(?:^|(?<=,))源(?:坐标系|投影)?(?:为|是)?:?" + PARCEL_CODE + r"(?=,|$)")
ZONE_WORDS = (
    r"前后|两期|双期|双时相|同网格|单波段|多波段|遥感|影像|栅格|geotiff|共同有效区域|"
    r"按地块|按宗地|汇总|面积|统计|变化|像元数?|取|求|和|先|再|计算|比较|对比|"
    r"检测|的|绝对差值?|差值|并|按|有啥|[?,]"
)


def inspection_request(clean: str, previous: Json | None = None) -> Json | None:
    if re.search(r"\d\s+\d", clean):
        return None
    raw = re.sub(r"\s+", "", clean).lower()
    if previous and previous.get("parcelInspection") and (code := re.fullmatch(PARCEL_REPLY, raw)):
        require_zonal_projection(int(code[1]))
        return dict(previous["parcelInspection"]) | {"source": int(code[1])}
    head, _, last = raw.rpartition(",")
    source: Json = {}
    if head and (code := re.fullmatch(PARCEL_CRS, last)):
        raw = head
        source["source"] = int(code[1])
    plain = (
        r"(?:先)?(?:看看|看一下)(?:这|前后)?两(?:张|幅|景)(?:图|影像|卫星图)和(?:地块|宗地)能不能一起算"
    )
    if re.match(rf"^{plain}(?=,|$)", raw):
        raw = re.sub(rf"^{plain}(?=,|$)", "核对两期影像", raw, count=1)
        source.setdefault("source", None)
    if request := inspect_images_request(raw):
        if source.get("source"):
            require_zonal_projection(source["source"])
        return request | source
    return None


def inspect_images_request(raw: str) -> Json | None:
    images = r"(?:(?:前后两期|两期|双时相)(?:遥感)?(?:影像|栅格|geotiff)|(?:这|前后)?两(?:张|幅|景)(?:图|影像|卫星图))"
    if re.fullmatch(
        rf"(?:请|帮我)?(?:检查|核对|预检)(?:一下)?{images}(?:的?网格)?"
        rf"|{images}(?:能否|能不能|能|可以)(?:直接)?(?:比较|对比|做差)(?:吗)?",
        raw,
    ):
        return {"grid_only": True}
    pattern = rf"(?:请|帮我)?(?:检查|核对|预检)(?:一下)?{SCENE},?{BAND}"
    ask = rf"{SCENE},?{BAND}(?:能否|能|可以)(?:直接)?(?:比较|对比|做差)(?:吗)?"
    if match := re.fullmatch(pattern, raw) or re.fullmatch(ask, raw):
        number = int(match[1] or match[2] or match[3])
        if "单波段" in raw and number != 1:
            raise Issue("band_range")
        return {"band": number}
    return None


def threshold_value(number: str) -> float:
    # Check the typed decimal first. A float can round an out-of-range value onto either limit.
    value = Decimal(number)
    if not Decimal(str(PAIR_MIN)) <= value <= Decimal(str(PAIR_MAX)):
        raise DetailedIssue("params", zh.PAIR_LIMIT)
    # The comparison and saved query use the shortest decimal form of the
    # float. Rounding a threshold down onto a sample can include an extra pixel.
    limit = float(value)
    if Decimal(str(limit)) != value:
        raise DetailedIssue("params", zh.PAIR_PRECISION)
    return limit


def without_values(text: str, band: re.Match[str], limit: re.Match[str]) -> str:
    # A second substitution over a shorter string could consume new digits across the gap.
    first, last = sorted((band, limit), key=lambda m: m.start())
    if first.end() > last.start() or ("单波段" in text and "多波段" in text):
        raise DetailedIssue("params", zh.PAIR_NUMBERS)
    rest = text[: first.start()] + text[first.end() : last.start()] + text[last.end() :]
    rest = re.sub(r"(?<=影像),(?:单|多)波段影像(?=,|$)", "", rest, count=1)
    if re.findall(PARCEL_CRS, text) != re.findall(PARCEL_CRS, rest):
        raise Issue("split_code")
    return rest.strip(",")


def validity_focus(text: str, previous: Json | None) -> bool:
    """A new comparison chooses its own summary. A parameter reply keeps the request."""
    if "有效性" in text:
        return True
    return bool(previous and previous.get("validityPending")) and all(
        re.fullmatch(BAND, part) or re.fullmatch(LIMIT, part) for part in text.split(",")
    )


def whole_grid_terms(text: str) -> str:
    """Validity groups already cover the full grid. Never turn a parcel request into one."""
    if "有效性" not in text:
        return text
    head, *clauses = text.split(",")
    if not re.fullmatch(ANALYSIS, head):
        return text
    metrics = [
        clause
        for clause in clauses
        if re.fullmatch(r"(?:做|按)?(?:全图)?有效性分区统计|统计全图像元有效性", clause)
    ]
    if not metrics:
        return text
    if len(metrics) != 1 or any("地块" in part or "宗地" in part for part in clauses):
        raise Issue("scope")
    clauses.remove(metrics[0])
    return ",".join([head, *clauses])


def initial_scope(parts: list[str]) -> Json | None:
    # Accept a comparison without numbers only if the entire scope is understood.
    head, *tail = parts
    if not (re.fullmatch(ANALYSIS, head) and re.search("比较|对比|比一比|变化|差值|差异", head)):
        return None
    query: Json = {"needPairValues": True}
    if "单波段" in head:
        query["single"] = True
    if not tail or tail == ["统计变化面积"]:
        return query
    if not re.fullmatch(r"按(?:地块|宗地)(?:统计|汇总)变化面积", tail[0]):
        return None
    if len(tail) == 1:
        return query | {"needParcelSource": True}
    if len(tail) == 2 and (code := re.fullmatch(PARCEL_CRS, tail[1])):
        require_zonal_projection(int(code[1]))
        return query | {"source": int(code[1])}
    return None


def pair_values(text: str, pending: Json) -> Json | None:
    if not re.match(r"(?:第[^,]*(?:层|波段)|波段|\d+波段|(?:(?:绝对)?差值?|变化)?阈值)", text):
        return None
    fields = dict(pending)
    del fields["needPairValues"]
    for part in text.split(","):
        if "band" not in fields and (band := re.fullmatch(BAND, part)):
            number = int(band[1] or band[2] or band[3])
            if fields.pop("single", False) and number != 1:
                raise Issue("band_range")
            fields["band"] = number
        elif "threshold" not in fields and (threshold := re.fullmatch(LIMIT, part)):
            fields["threshold"] = threshold_value(threshold[1])
        else:
            raise DetailedIssue("params", zh.PAIR_NUMBERS)
    return fields


def partial_request(text: str, previous: Json | None) -> Json | None:
    """Keep one unambiguous field, never complete a malformed pair with an old value."""
    if previous and (pending := previous.get("pairPending")):
        if pending.get("needPairValues"):
            if supplied := pair_values(text, pending):
                return supplied
        elif "band" in pending:
            if threshold := re.fullmatch(LIMIT, text):
                return dict(pending) | {"threshold": threshold_value(threshold[1])}
            if re.match(r"(?:(?:绝对)?差值?|变化)?阈值", text) and not re.search(
                "两期|双时相|双期", text
            ):
                raise DetailedIssue("params", zh.PAIR_LIMIT)
        else:
            if band := re.fullmatch(BAND, text):
                number = int(band[1] or band[2] or band[3])
                values = dict(pending)
                if values.pop("single", False) and number != 1:
                    raise Issue("band_range")
                return values | {"band": number}
            if re.fullmatch(r"(?:第[^,]*(?:层|波段)|波段[^,]*|[\d.]+波段)", text):
                raise DetailedIssue("params", zh.PAIR_BAND_REPLY)

    clauses = text.split(",")
    if scope := initial_scope(clauses):
        return scope
    if len(clauses) < 2 or not re.fullmatch(ANALYSIS, clauses[0]):
        return None
    query: Json = {}
    if band := re.fullmatch(BAND, clauses[1]):
        number = int(band[1] or band[2] or band[3])
        if "单波段" in clauses[0] and number != 1:
            raise Issue("band_range")
        query["band"] = number
    elif threshold := re.fullmatch(LIMIT, clauses[1]):
        query["threshold"] = threshold_value(threshold[1])
        if "单波段" in clauses[0]:
            query["single"] = True
    else:
        return None
    if len(clauses) == 2 or clauses[2:] == ["统计变化面积"]:
        return query
    if not re.fullmatch(r"按(?:地块|宗地)(?:统计|汇总)变化面积", clauses[2]):
        return None
    if len(clauses) == 3:
        return query | {"needParcelSource": True}
    if len(clauses) == 4 and (code := re.fullmatch(PARCEL_CRS, clauses[3])):
        require_zonal_projection(int(code[1]))
        return query | {"source": int(code[1])}
    return None


def change_request(text: str, previous: Json | None) -> Json | None:
    if previous and previous.get("zonalPending") and (answer := re.fullmatch(PARCEL_REPLY, text)):
        require_zonal_projection(int(answer[1]))
        return dict(previous["zonalPending"]) | {"source": int(answer[1])}
    if previous and "checkedBand" in previous and (answer := re.fullmatch(LIMIT, text)):
        return {"band": previous["checkedBand"], "threshold": threshold_value(answer[1])}
    if previous and "threshold" in previous and (update := re.fullmatch(LIMIT, text)):
        return previous | {"threshold": threshold_value(update[1])}
    if (
        previous
        and ("checkedBand" in previous or "threshold" in previous)
        and re.match(r"(?:(?:绝对)?差值?|变化)?阈值", text)
        and not re.search("两期|双时相|双期", text)
    ):
        raise DetailedIssue("params", zh.PAIR_LIMIT)
    # Only normalize a complete opening clause. Keep the original words for source quotes.
    text = PLAIN_COMPARISON.sub("比较两期影像", text, count=1)
    text = whole_grid_terms(text)
    if partial := partial_request(text, previous):
        return partial
    if "阈值" not in text:
        if re.fullmatch(ANALYSIS, text.split(",")[0]) and re.search("波段|层|b[0-9]", text):
            raise DetailedIssue("params", zh.PAIR_NUMBERS)
        return None
    text = change_terms(text)
    bands = list(re.finditer(BAND, text))
    limits = list(re.finditer(LIMIT, text))
    if len(bands) != 1 or len(limits) != 1:
        if re.search("两期|双期|双时相|遥感影像变化", text):
            raise DetailedIssue("params", zh.PAIR_NUMBERS)
        return None
    band = int(bands[0][1] or bands[0][2] or bands[0][3])
    if "单波段" in text and band != 1:
        raise Issue("band_range")
    rest = without_values(text, bands[0], limits[0])
    threshold = threshold_value(limits[0][1])
    if re.search(r"按(?:地块|宗地)(?:统计|汇总)", rest):
        if not re.search("变化|差值|面积|像元|绝对差", text):
            raise Issue("zonal_metric")
        if has_alternative(rest):
            raise DetailedIssue("scope", zh.PARCEL_PROJECTION_CHOICE)
        codes = re.findall(PARCEL_CRS, rest)
        # Only set aside one intact source clause. Removing the band or threshold
        # must never join digits or turn an embedded code into a separate clause.
        unassigned = UNASSIGNED_SOURCE.findall(rest)
        residual = re.sub(PARCEL_CRS, "", UNASSIGNED_SOURCE.sub("", rest))
        if (
            len(codes) + len(unassigned) > 1
            or unassigned != UNASSIGNED_SOURCE.findall(text)
            or not re.search("两期|双期|双时相", residual)
            or re.sub(ZONE_WORDS, "", residual)
        ):
            raise Issue("scope")
        query: Json = {"band": band, "threshold": threshold}
        if unassigned:
            return query | {"needParcelSource": True, "clarifyParcel": True}
        if not codes:
            return query | {"needParcelSource": True}
        require_zonal_projection(int(codes[0]))
        return query | {"source": int(codes[0])}
    rest = re.sub(r",+统计变化面积$", "", rest)
    rest = re.sub(r"^用(?=对比|比较)", "", rest)
    if not re.fullmatch(ANALYSIS, rest):
        raise Issue("scope")
    return {"band": band, "threshold": threshold}
