import re
import unicodedata
from dataclasses import dataclass

from sa_spec import zh
from sa_spec.models import Issue, Json

from sa_agent.distance import normalize


@dataclass(frozen=True)
class Intent:
    action: str
    query: Json
    example: bool = False
    defaulted: bool = False


def parse(text: str, previous: Json | None, has_files: bool = False) -> Intent:
    clean = unicodedata.normalize("NFKC", text).strip().strip("。！？!?")
    raw = re.sub(r"\s+", "", clean).lower()
    if re.fullmatch(
        r"(?:帮我|请)?(?:这份数据有什么问题|检查(?:一下)?这份数据|数据体检|检查数据|预检|看看数据有没有问题|数据检查)",
        raw,
    ):
        return Intent("check", {})
    if re.fullmatch("重做|恢复上一操作|取消撤销|恢复刚才的修改", raw):
        return Intent("redo", {})
    if re.fullmatch("撤回|撤销|退回去|退回|回到上一版|退回上一版|上一版|不对,?退回去", raw):
        return Intent("undo", {})
    sample = bool(re.search("示例|样例|演示数据", raw))
    if sample and has_files:
        raise Issue("scope")
    old = {} if sample or has_files else (previous or {})
    title = re.fullmatch(
        r"(?:把|将)?(?:刚才那张图的?|这张图的?|地图的?|图的?)?(?:标题|图名|名字|名称)\s*(?:改成|设为|换成|改为|叫|改叫|改一下为)\s*(.+)",
        clean,
    )
    if title:
        if not old or old.get("needMeridian"):
            raise Issue("missing")
        return Intent("rename", old | {"title": title[1].strip('“”‘’「」" ')})
    start = (
        r"(?:请|帮我)?(?:把|将)?(?:这批|这些|这份|刚才的)?(?:坐标|测点|点位|点数据|点表)?"
        r"(?:转成|转为|转换到|转换成|转换为|投影到|转到|转回|反算为|反算成|反算|改成|换成)?"
    )
    datum = r"(?:cgcs|国家)?2000(?:坐标系)?"
    if re.fullmatch(start + rf"(?:(?:{datum})?(?:经纬度|经纬度坐标|经度纬度|地理坐标)|epsg:?4490)", raw):
        return Intent("geographic", {"title": zh.GEO_TITLE, "target": 4490})
    if re.fullmatch(start + datum + r"(?:坐标)?", raw):
        return Intent("ask_crs", {})
    ask = re.fullmatch(start + rf"(?:{datum})?(?:三|3)度带(?:坐标)?(?:,?(加带号|不加带号))?", raw)
    if ask:
        return Intent("ask_meridian", {"prefix": ask[1] == "加带号"})
    if old.get("needMeridian") or "meridian" in old or old.get("target") == 4490:
        cm = re.fullmatch(r"(?:改成|换成|用)?(?:中央经线)?(\d{2,3})(?:度|°)?", raw)
        zone = re.fullmatch(r"(?:改成|换成|用)?第?(\d{2})带", raw)
        if cm or zone:
            meridian = int(cm[1]) if cm else int(zone[1]) * 3 if zone else 0
            if meridian % 3 or not 75 <= meridian <= 135:
                raise Issue("band")
            return Intent(
                "project",
                {
                    "meridian": meridian,
                    "prefix": old.get("prefix", False),
                    "title": old.get("title", zh.PROJECTION_TITLE),
                },
            )
    projection = re.fullmatch(
        start
        + datum
        + r"(?:三|3)度带[,，]?(?:中央经线)?(\d{2,3})(?:度|°)(?:[,，]?(不加带号|加带号|带带号|不带带号))?",
        raw,
    )
    if projection:
        meridian = int(projection[1])
        if not 75 <= meridian <= 135 or meridian % 3:
            raise Issue("band")
        return Intent(
            "project",
            {
                "meridian": meridian,
                "prefix": projection[2] in ("加带号", "带带号"),
                "title": zh.PROJECTION_TITLE,
            },
        )
    if old.get("target") == 4490 or old.get("needMeridian"):
        old = {}
    if "meridian" in old:
        if raw in ("加带号", "带上带号", "加上带号", "不加带号", "去掉带号", "不要带号"):
            return Intent("project", old | {"prefix": raw in ("加带号", "带上带号", "加上带号")})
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
    if not (buffer or numbers or sides or sample or re.search(r"水源|河流|河边|地块|附近|你定", raw)):
        raise Issue("unknown")
    # Never execute a partially understood filter or a second, unparsed action.
    residual = re.sub(
        r"\d+(?:\.\d+)?米|我要那个|我要|缓冲区?|覆盖面积|请|帮我|找出|查找|看看|查询|查一下|查|哪些|所有|有|地块|田块|水源|河流|河边|水井|周边|周围|附近|距离|离|距|以内|内|范围|的|和|选出|统计|面积|共|多少|多远|是多少|是|在|给我|一共|出图|画图|用|示例|样例|演示|数据|试试|换成|改成|改为|半径|调到|调整为|设为|只|算|东|西|边|侧|那片|这片|等等|等一下|全部|所有|两边|不限|你定|再|重新|做|一遍|一下|一下子|分析|[,、:。?！!]",
        "",
        normalized,
    )
    if residual:
        raise Issue("unknown")
    default = not numbers and (sample or "你定" in raw)
    if not (numbers or default or old):
        return Intent("ask_buffer" if buffer else "ask", {})
    radius = float(numbers[0][:-1]) if numbers else 500 if default else old["radius"]
    return Intent(
        "buffer" if buffer else "query",
        {
            "radius": radius,
            "side": sides[0] if sides else old.get("side", "all"),
            "title": zh.BUFFER_TITLE if buffer else old.get("title", zh.TITLE),
            "unit": "m",
        },
        sample,
        default,
    )
