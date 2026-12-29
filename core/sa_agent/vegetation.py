"""Recognize an entire single-scene request. Never ignore suffixes or negation."""

import re

from sa_spec.models import Issue, Json

REVIEW = r"(?:我)?已(?:核对产品说明|核实波段用途)"
ROLE = r"(?:红光|近红外)"
INDEX = r"(?:[1-9][0-9]{0,4})"
LEVEL = r"(?:波段|层)"
BAND = rf"(?:{ROLE}(?:波段)?(?:为|是|用|:)?第?{INDEX}{LEVEL}?|第?{INDEX}{LEVEL}(?:为|是|的|:)?{ROLE})"
PAIR = rf"{BAND}(?:和|及|与|、|,){BAND}"
REQUEST = (
    r"(?:麻烦你)?(?:请)?(?:帮我|我想)?(?:用这幅(?:卫星|遥感)?影像)?"
    r"(?:计算一下|计算|算一下|算算|算|生成|求|做|重新计算)?"
    r"(?:(?:单景|这景|这张|这幅|一景)(?:(?:遥感|卫星)?影像的?)?)?"
    r"(?:ndvi|归一化植被指数|归一化差值植被指数|植被指数)"
)


def vegetation(raw: str) -> tuple[str, Json] | None:
    reviewed = re.match(rf"^{REVIEW},", raw)
    if reviewed:
        raw = raw[reviewed.end() :]
        if not re.fullmatch(rf"{REQUEST},{PAIR}", raw):
            raise Issue("params")
    if re.fullmatch(rf"{REQUEST}(?:,红光和近红外)?(?:,?(?:出|画)(?:一?张)?图)?", raw):
        return "ndvi", {}
    if re.fullmatch(rf"用b04(?:和|与|、)b08{REQUEST}", raw):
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
