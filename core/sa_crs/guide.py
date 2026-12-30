"""Local EPSG strip lookup adapted from the archived buffer projection guide."""

import math
import re
from collections.abc import Mapping, Sequence
from functools import lru_cache
from typing import NotRequired, TypedDict

from pyproj import CRS, Transformer
from pyproj.database import query_crs_info
from pyproj.enums import PJType
from pyproj.exceptions import ProjError
from sa_spec import zh
from sa_spec.models import Issue, Json, is_utm

from sa_crs.zones import Limits, strictly_inside, three_degree_limits, utm_limits

_PATTERNS = {
    4490: re.compile(r"CGCS2000 / 3-degree Gauss-Kruger CM (\d+)E"),
    4326: re.compile(r"WGS 84 / UTM zone (\d+[NS])"),
}


class Candidate(TypedDict):
    epsg: int
    label: str
    limits: list[float]


@lru_cache(maxsize=2)
def _zones(source: int) -> tuple[tuple[int, str, Limits], ...]:
    # 从随程序安装的 EPSG 库取编号及适用区，不用经度拼接编号。
    zones = []
    seen_codes: set[int] = set()
    entries = query_crs_info(auth_name="EPSG", pj_types=PJType.PROJECTED_CRS)
    if not entries:
        raise ProjError(zh.GUIDE_UNAVAILABLE)
    for info in entries:
        if not isinstance(getattr(info, "name", None), str):
            raise ProjError(zh.GUIDE_UNAVAILABLE)
        match = _PATTERNS[source].fullmatch(info.name)
        if not match:
            continue
        # 不能跳过已匹配但损坏的登记项，否则可能把其余项误作唯一候选。
        registration = getattr(info, "area_of_use", None)
        bounds = getattr(registration, "bounds", None)
        if (
            getattr(info, "auth_name", None) != "EPSG"
            or getattr(info, "deprecated", None) is not False
            or not isinstance(getattr(info, "code", None), str)
            or not re.fullmatch(r"[1-9][0-9]{3,4}", info.code)
            or not isinstance(bounds, tuple)
        ):
            raise ProjError(zh.GUIDE_UNAVAILABLE)
        code = int(info.code)
        if source == 4490 and not 4534 <= code <= 4554 or source == 4326 and not is_utm(code):
            raise ProjError(zh.GUIDE_UNAVAILABLE)
        # The same datum covers both UTM hemispheres. Rebind the name and extent
        # to this EPSG definition before caching the index as a valid suggestion.
        definition = CRS.from_epsg(code)
        area = definition.area_of_use
        if area is None or definition.name != info.name or area.bounds != bounds:
            raise ProjError(zh.GUIDE_UNAVAILABLE)
        registered = area.bounds
        if source == 4490:
            central = int(match[1])
            limits = three_degree_limits(registered, central_meridian_deg=central)
            label = zh.GUIDE_CGCS.format(central=central)
        else:
            limits = utm_limits(
                registered,
                zone=int(match[1][:-1]),
                hemisphere="N" if match[1].endswith("N") else "S",
            )
            label = zh.GUIDE_UTM.format(zone=match[1])
        # 同一编号重复登记是查询异常，不把它缓存成正常的多候选结果。
        if code in seen_codes:
            raise ProjError(zh.GUIDE_UNAVAILABLE)
        seen_codes.add(code)
        zones.append((code, label, limits))
    if not zones:
        # 已支持的基准查不到任何带时，不把本机登记库故障缓存为正常查询结果。
        raise ProjError(zh.GUIDE_UNAVAILABLE)
    return tuple(zones)


def vector_transformer(base: CRS, target: CRS) -> Transformer:
    return Transformer.from_crs(base, target, always_xy=True, allow_ballpark=False)


def _candidate(source: int, bounds: Sequence[float], radius: float) -> Candidate | None:
    if not math.isfinite(radius) or radius < 0:
        raise ProjError(zh.GUIDE_UNAVAILABLE)
    matches = [z for z in _zones(source) if strictly_inside(bounds, z[2])]
    if len(matches) != 1:
        return None
    code, label, limits = matches[0]
    target = CRS.from_epsg(code)
    base = target.geodetic_crs
    if not base or base.to_epsg() != source:
        return None
    tr = vector_transformer(base, target)
    if tr is None:
        raise ProjError(zh.GUIDE_UNAVAILABLE)
    # 对目标层在候选米制投影内扩展外接矩形。保守筛除临界带，不能用中心点代替全层。
    if radius:
        left, bottom, right, top = bounds
        projected = tr.transform_bounds(left, bottom, right, top, errcheck=True)
        west_e, south_n, east_e, north_n = projected
        if not all(map(math.isfinite, projected)) or west_e > east_e or south_n > north_n:
            raise ProjError(zh.GUIDE_UNAVAILABLE)
        padded = tr.transform_bounds(
            west_e - radius,
            south_n - radius,
            east_e + radius,
            north_n + radius,
            direction="INVERSE",
            errcheck=True,
        )
        if not strictly_inside(padded, limits):
            return None
    return {"epsg": code, "label": label, "limits": list(limits)}


def utm_candidate(bounds: Sequence[float]) -> Candidate | None:
    return point_candidate(4326, bounds)


def point_candidate(source: int, bounds: Sequence[float]) -> Candidate | None:
    if source not in _PATTERNS:
        raise Issue("datum")
    try:
        return _candidate(source, bounds, 0)
    except (ProjError, ValueError, ArithmeticError) as exc:
        raise Issue("crs") from exc


class LayerParameters(TypedDict):
    source: int
    radius: float


class ReportParameters(LayerParameters):
    epsg: int


class LayerDetails(TypedDict):
    embedded: bool
    geographic_bounds: NotRequired[list[float]]


class LayerGuide(TypedDict):
    source: int
    bounds: list[float]
    embedded: bool
    candidate: Candidate | None
    reason: str
    unavailable: bool


def parameters(values: Mapping[str, object]) -> ReportParameters:
    source, epsg, radius = values.get("source"), values.get("epsg"), values.get("radius")
    if type(source) is not int or type(epsg) is not int:
        raise Issue("params")
    if isinstance(radius, bool) or not isinstance(radius, (float, int)):
        raise Issue("params")
    if not math.isfinite(radius) or radius < 0:
        raise Issue("params")
    return {"source": source, "epsg": epsg, "radius": radius}


def layer(params: LayerParameters, details: LayerDetails, parcel: bool) -> LayerGuide | None:
    source, bounds = params["source"], details.get("geographic_bounds")
    if source not in _PATTERNS or bounds is None:
        return None
    extent = list(bounds)
    unavailable = False
    try:
        choice = _candidate(source, extent, 0 if parcel else params["radius"])
    except (ProjError, ValueError, ArithmeticError):
        choice = None
        unavailable = True
    return {
        "source": source,
        "bounds": extent,
        "embedded": details["embedded"],
        "candidate": choice,
        "unavailable": unavailable,
        "reason": zh.GUIDE_UNAVAILABLE if unavailable else "" if choice else zh.GUIDE_NO_ZONE,
    }


def common(source: int, sites: list[float], parcels: list[float], radius: float) -> Json:
    params: LayerParameters = {"source": source, "radius": radius}
    first = layer(params, {"embedded": True, "geographic_bounds": sites}, False)
    second = layer(params, {"embedded": True, "geographic_bounds": parcels}, True)
    evidence: Json = {
        "source": source,
        "sites": list(sites),
        "parcels": list(parcels),
        "radius": radius,
        "candidate": None,
    }
    if first is None or second is None:
        evidence["reason"] = zh.GUIDE_GEOGRAPHIC
    elif first["unavailable"] or second["unavailable"]:
        evidence["reason"] = zh.GUIDE_UNAVAILABLE
    elif (candidate := first["candidate"]) is None or candidate != second["candidate"]:
        evidence["reason"] = zh.GUIDE_NO_COMMON
    else:
        evidence["candidate"] = candidate
        evidence["reason"] = zh.GUIDE_OPTION.format(**candidate)
    return evidence


def comparison(params: ReportParameters, evidence: Json) -> str:
    text = zh.GUIDE_USED.format(epsg=params["epsg"], reason=evidence["reason"])
    if candidate := evidence.get("candidate"):
        text += zh.GUIDE_MATCH if candidate["epsg"] == params["epsg"] else zh.GUIDE_MISMATCH
    return text


def report(params: ReportParameters, sites: LayerDetails, parcels: LayerDetails) -> str | None:
    a, b = sites.get("geographic_bounds"), parcels.get("geographic_bounds")
    if a is None or b is None or params["source"] not in _PATTERNS:
        return None
    return comparison(params, common(params["source"], a, b, params["radius"]))
