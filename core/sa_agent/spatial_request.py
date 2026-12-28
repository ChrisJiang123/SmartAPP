"""Require both projected CRSs, ellipsoidal heights, and an explicit transform convention."""

import re

from sa_crs.helmert import frame
from sa_spec import zh
from sa_spec.models import Issue, Json

MODEL = r"(?:布尔沙|布尔莎|三维)?七参数|三维四参数"
CODE = r"(源|参考|目标)(?:点)?(?:坐标系|投影)?(?:为|是)?epsg:?([1-9]\d{3,4})(?!\d)"
METHODS = {
    "position_vector": r"位置矢量法?|位置向量法?",
    "coordinate_frame": r"坐标框架法?|坐标系旋转法?",
    "translation_scale": r"三平移(?:和|加)?一尺度差?",
}


def spatial_request(raw: str, previous: Json | None) -> tuple[str, Json] | None:
    pending = (previous or {}).get("spatialPending")
    names = re.findall(MODEL, raw)
    if not names and not pending:
        return None
    if not names and not re.search("epsg|椭球高|大地高|平移|框架|矢量|向量|旋转|高程", raw):
        return None
    if len(names) > 1:
        raise Issue("scope")
    data: Json = {} if names else dict(pending or {})
    if names:
        data["model"] = 4 if "四" in names[0] else 7
    rest = re.sub(MODEL, "", raw)
    supplied: Json = {}
    for role, code in re.findall(CODE, rest):
        key = "epsg" if role == "源" else "target_epsg"
        if key in supplied:
            raise Issue("survey_references")
        frame(int(code))
        supplied[key] = int(code)
    rest = re.sub(CODE, "", rest)
    if re.search("1985|正常高|海拔|独立高程", rest):
        raise Issue("spatial_height")
    if re.search(r"椭球高|大地高", rest):
        supplied["datum"] = "椭球高"
        rest = re.sub(r"椭球高|大地高", "", rest)
    for method, pattern in METHODS.items():
        if re.search(pattern, rest):
            if "variant" in supplied or (method == "translation_scale") != (data["model"] == 4):
                raise Issue("scope")
            supplied["variant"] = method
            rest = re.sub(pattern, "", rest, count=1)
    if re.sub(r"请|帮我|计算|解算|拟合|采用|使用|用|按照|按|公共点|共同|都是|均为|的|,", "", rest):
        raise Issue("scope")
    if any(k in data and v != data[k] for k, v in supplied.items()):
        raise Issue("survey_references")
    data.update(supplied)
    if not {"variant", "epsg", "target_epsg", "datum"}.issubset(data):
        return "ask_helmert", data
    del data["model"]
    data["title"] = zh.HELMERT_TITLES[data["variant"]]
    return "survey", data


def missing(data: Json) -> str:
    items = []
    if "epsg" not in data or "target_epsg" not in data:
        items.append(zh.SPATIAL_REFERENCES)
    if "datum" not in data:
        items.append(zh.SPATIAL_DATUM)
    if "variant" not in data:
        items.append(zh.SPATIAL_MODEL[data["model"]])
    return "".join(items[:2])
