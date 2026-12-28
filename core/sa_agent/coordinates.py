"""Parse complete target requests. An answer to a source question is handled by the job."""

import re

from sa_crs.points import projected_code, projection_parameters
from sa_spec import zh
from sa_spec.models import Issue, Json, is_utm

from sa_agent.distance import integer

START = (
    r"(?:请)?(?:帮我)?(?:把|将)?(?:这批|这些|这份|刚才的)?(?:坐标|测点|点位|点数据|点表)?"
    r"(?:换带到|换带至|转带到|转带至|转成|转为|转换到|转换成|转换为|投影到|投影至|转到|转回|还原为|反算为|反算成|反算|"
    r"改成|改为|换成|采用|用|目标(?:投影|坐标系)(?:是|为|:)?|输出坐标系(?:是|为|:)?)?"
)
DATUM = r"(?:cgcs|国家)?2000(?:坐标系)?"
STRIP = rf"(?:{DATUM})?(?:三|3)度分?带(?:坐标)?"
SIX = rf"(?:{DATUM})?(?:六|6)度分?带(?:坐标)?"
VALUE = r"(?:[1-9][0-9]{1,2}|[零一二三四五六七八九十百]{2,6})"
CENTRE = rf"(?:(?:中央经线|中央子午线)(?:是|为|:)?|东经)?(?P<lon>{VALUE})(?:度|°)"
ZONE = rf"第?(?P<zone>{VALUE})带"
WITH = ("加带号", "带上带号", "加上带号", "带带号", "保留带号")
WITHOUT = ("不加带号", "去掉带号", "不要带号", "不带带号")
PREFIX = r"(?P<prefix>" + "|".join((*WITH, *WITHOUT)) + r")"
SUFFIX = rf"(?:,?{PREFIX})?"


_NUMBER = r"[-+]?[0-9]+(?:\.[0-9]+)?"
_CHANGE = r"(?:改成|改为|换成|设为|为|是|:)?"
LOCAL_FIELDS = {
    "gaussian_height": rf"抵偿面椭球高{_CHANGE}({_NUMBER})(?:米|m)",
    "gaussian_latitude": rf"按纬度({_NUMBER})(?:度|°)的高斯平均曲率半径",
    "scale_factor": rf"(?:中央经线)?比例因子{_CHANGE}({_NUMBER})",
    "central": rf"(?:中央经线|中央子午线){_CHANGE}({_NUMBER})(?:度|°)",
    "false_east": rf"东加常数{_CHANGE}({_NUMBER})(?:米|m)",
    "false_north": rf"北加常数{_CHANGE}({_NUMBER})(?:米|m)",
}


def custom_request(clean: str, old: Json) -> Json | None:
    text = re.sub(r"\s+", "", clean).lower()
    if "抵偿" in text and "抵偿面椭球高" not in text:
        raise Issue("custom_height")
    if not (
        "自定义" in text
        or "加常数" in text
        or "比例因子" in text
        or "抵偿" in text
        or "高斯平均曲率半径" in text
        or ("central" in old and text.startswith(("中央经线", "中央子午线")))
    ):
        return None
    if re.search(r"[\d.]\s+[\d.]", clean):
        raise Issue("custom_params")
    header = re.match(START + DATUM + r"自定义(?:3|三)度分?带(?:坐标)?[,:]?", text)
    if not header and "central" not in old:
        raise Issue("custom_params")
    parts = re.split("[,、]", text[header.end() :] if header else text)
    params: Json = {}
    for item in parts:
        for key, pattern in LOCAL_FIELDS.items():
            if m := re.fullmatch(pattern, item):
                if key in params:
                    raise Issue("custom_params")
                params[key] = float(m[1])
                break
        else:
            raise Issue("custom_params")
    combined = params if header else old | params
    if ("gaussian_height" in combined) != ("gaussian_latitude" in combined) or (
        "gaussian_height" in combined and "scale_factor" in combined
    ):
        raise Issue("custom_height")
    if header:
        if not {"central", "false_east", "false_north"} <= params.keys():
            raise Issue("custom_params")
        return {"title": zh.CUSTOM_TITLE, **params}
    return old | params


def _meridian(match: re.Match[str]) -> int:
    raw = match["lon"] or match["zone"]
    try:
        value = int(raw) if raw.isascii() else integer(raw)
    except ValueError as exc:
        raise Issue("band") from exc
    return value if match["lon"] else 3 * value


def _project(meridian: int, prefix: bool, title: str = zh.PROJECTION_TITLE) -> tuple[str, Json]:
    projected_code(meridian, prefix)
    return "project", {"meridian": meridian, "prefix": prefix, "title": title}


def _six(meridian: int, prefix: bool, title: str = zh.SIX_TITLE) -> tuple[str, Json]:
    projected_code(meridian, prefix, 6)
    return "project", {"meridian": meridian, "prefix": prefix, "title": title, "width": 6}


def _six_meridian(m: re.Match[str]) -> int:
    return _meridian(m) if m["lon"] else 2 * _meridian(m) - 3


def _utm(code: int) -> tuple[str, Json]:
    label = str(code % 100) + ("S" if code >= 32700 else "N")
    title = zh.WGS_TITLE if code == 4326 else zh.UTM_TITLE.format(zone=label)
    return "utm", {"target": code, "title": title}


def coordinate_request(text: str, old: Json) -> tuple[str, Json] | None:
    if re.fullmatch(
        r"(?:请)?(?:把|将)?(?:wgs84)?utm(?:点表|坐标)?(?:转成|转回|反算为|反算成|反算)(?:wgs84)?(?:经纬度|地理坐标)",
        text,
    ):
        return _utm(4326)
    if match := re.fullmatch(
        START + r"(?:wgs84/?)?utm(?:投影|坐标)?(?:(?:zone|第)?(\d{1,2})带?(n|s|北半球|南半球)?)?", text
    ):
        if match[1] is None:
            return "ask_utm", {}
        zone = int(match[1])
        if not 1 <= zone <= 60:
            raise Issue("utm_band")
        if match[2] is None:
            return "ask_utm", {"zone": zone}
        return _utm((32600 if match[2] in ("n", "北半球") else 32700) + zone)
    if is_utm(old.get("target", 0)) and re.fullmatch(
        START + r"(?:wgs84)?(?:经纬度|地理坐标|经纬度坐标)(?:epsg:?4326)?", text
    ):
        return _utm(4326)
    if re.fullmatch(START + r"(?:web|网页|伪)墨卡托(?:投影|坐标)?(?:epsg:?3857)?", text):
        return "web", {"target": 3857, "title": zh.WEB_TITLE}
    if re.fullmatch(START + r"wgs84(?:经纬度|地理坐标|经纬度坐标)(?:epsg:?4326)?", text):
        return "web", {"target": 4326, "title": zh.WGS_TITLE}
    if old.get("target") in (4326, 3857) and re.fullmatch(START + r"(?:经纬度|地理坐标)", text):
        return "web", {"target": 4326, "title": zh.WGS_TITLE}
    if "epsg" in text:
        code = re.fullmatch(START + r"epsg:?([1-9][0-9]{3,4})" + SUFFIX, text)
        if not code:
            raise Issue("target_code")
        if is_utm(int(code[1])):
            if code["prefix"]:
                raise Issue("target_conflict")
            return _utm(int(code[1]))
        if code[1] == "4490":
            if code["prefix"]:
                raise Issue("target_code")
            return "geographic", {"title": zh.GEO_TITLE, "target": 4490}
        meridian, prefix = projection_parameters(int(code[1]))
        if code["prefix"] and (code["prefix"] in WITH) != prefix:
            raise Issue("target_conflict")
        if 4491 <= int(code[1]) <= 4512:
            return _six(meridian, prefix)
        return _project(meridian, prefix)
    if re.fullmatch(START + rf"(?:{DATUM})?(?:经纬度|经纬度坐标|经度纬度|地理坐标)", text):
        return "geographic", {"title": zh.GEO_TITLE, "target": 4490}
    if re.fullmatch(START + DATUM + r"(?:坐标)?", text):
        return "ask_crs", {}
    if ask := re.fullmatch(START + SIX + SUFFIX, text):
        return "ask_meridian", {"width": 6, "prefix": ask["prefix"] in WITH}
    if six := re.fullmatch(START + SIX + rf",?(?:{CENTRE}|{ZONE})" + SUFFIX, text):
        return _six(_six_meridian(six), six["prefix"] in WITH)
    if ask := re.fullmatch(START + STRIP + SUFFIX, text):
        return "ask_meridian", {"prefix": ask["prefix"] in WITH}
    if direct := re.fullmatch(START + STRIP + rf",?(?:{CENTRE}|{ZONE})" + SUFFIX, text):
        return _project(_meridian(direct), direct["prefix"] in WITH)
    if old.get("needMeridian") or "meridian" in old or old.get("target") == 4490:
        answer = re.fullmatch(r"(?:改成|换成|用|采用)?" + rf"(?:{CENTRE}?|{ZONE})" + SUFFIX, text)
        if answer:
            prefix = answer["prefix"] in WITH if answer["prefix"] else old.get("prefix", False)
            title = old["title"] if "meridian" in old else zh.PROJECTION_TITLE
            if old.get("width") == 6:
                return _six(_six_meridian(answer), prefix, old.get("title", zh.SIX_TITLE))
            return _project(_meridian(answer), prefix, title)
    if "meridian" in old and text in (*WITH, *WITHOUT):
        return "project", old | {"prefix": text in WITH}
    return None
