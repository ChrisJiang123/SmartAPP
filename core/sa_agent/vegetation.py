"""Recognize an entire single-scene request. Never ignore suffixes or negation."""

import re

from sa_spec.models import Issue, Json

REVIEW = r"(?:我)?已(?:核对产品说明|核实波段用途)"
ROLE = r"(?:红光|近红外)"
INDEX = r"(?:[1-9][0-9]{0,4})"
LEVEL = r"(?:波段|层)"
BAND = rf"(?:{ROLE}(?:波段)?(?:为|是|用|:)?第?{INDEX}{LEVEL}?|第?{INDEX}{LEVEL}(?:为|是|的|:)?{ROLE})"
CONNECTOR = r"(?:和|及|与|、|,)"
PAIR = rf"{BAND}{CONNECTOR}{BAND}"
RED_CODE = r"红光(?:为|是|:)?b04"
NIR_CODE = r"近红外(?:为|是|:)?b08"
NAMED_PAIR = (
    rf"(?:{RED_CODE}{CONNECTOR}{NIR_CODE}|{NIR_CODE}{CONNECTOR}{RED_CODE}"
    rf"|b04{CONNECTOR}b08|b08{CONNECTOR}b04)"
)
REQUEST = (
    r"(?:麻烦你)?(?:请)?(?:帮我|我想)?(?:用这幅(?:卫星|遥感)?影像)?"
    r"(?:计算一下|计算|算一下|算算|算|生成|求|做|重新计算)?"
    r"(?:(?:单景|这景|这张|这幅|一景)(?:(?:遥感|卫星)?影像的?)?)?"
    r"(?:ndvi|归一化植被指数|归一化差值植被指数|植被指数)"
)


IMAGE = r"(?:这张|这幅|这景)(?:卫星|遥感)?(?:图|影像)"
LAYER_QUERY = (
    rf"(?:请)?(?:帮我)?(?:看看|查一下)?(?:{IMAGE}(?:里|的|中)?)?"
    r"(?:红光(?:和|与|、)近红外|近红外(?:和|与|、)红光)"
    r"(?:各|分别)?(?:在哪(?:一|两)层|(?:是|在)第几(?:层|波段))"
)
INDEX_MAP = (
    rf"(?:请)?(?:帮我|给我)?(?:用{IMAGE}(?:画|做|生成)一?张|"
    rf"(?:画|做|生成)一?张(?:{IMAGE}的)?|一张{IMAGE}的|把{IMAGE}做成)"
    r"(?:ndvi|归一化(?:差值)?植被指数|植被指数)图"
)


def vegetation(raw: str) -> tuple[str, Json] | None:
    if re.fullmatch(LAYER_QUERY, raw):
        return "bands", {}
    if re.fullmatch(INDEX_MAP, raw):
        return "ndvi", {}
    reviewed = re.match(rf"^{REVIEW},", raw)
    if reviewed:
        raw = raw[reviewed.end() :]
        if not re.fullmatch(rf"{REQUEST},{PAIR}", raw):
            raise Issue("params")
    if re.fullmatch(rf"{REQUEST}(?:,红光和近红外)?(?:,?(?:出|画)(?:一?张)?图)?", raw):
        return "ndvi", {}
    if re.fullmatch(rf"(?:(?:请|帮我)?用{NAMED_PAIR},?{REQUEST}|{REQUEST},{NAMED_PAIR})", raw):
        return "ndvi", {"named_pair": True}
    match = re.fullmatch(rf"{REQUEST},(?P<after>{PAIR}|{BAND})", raw)
    if match:
        phrase = match["after"]
    elif match := re.fullmatch(
        rf"(?:我想用|请用|用单景(?:遥感|卫星)?影像,|用)?(?P<before>{PAIR}),?{REQUEST}", raw
    ):
        phrase = match["before"]
    elif re.fullmatch(rf"{PAIR}|{BAND}", raw):
        phrase = raw
    else:
        return None
    args: Json = {}
    for part in re.finditer(BAND, phrase):
        key = "red_band" if "红光" in part[0] else "nir_band"
        if key in args:
            raise Issue("band_repeat")
        args[key] = int(re.findall(INDEX, part[0])[0])
    if len(set(args.values())) != len(args):
        raise Issue("band_same")
    if reviewed:
        args["reviewed_bands"] = True
    return ("bands" if phrase == raw else "ndvi"), args
