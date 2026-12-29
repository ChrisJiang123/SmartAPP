"""Recognize an entire single-scene request. Never ignore suffixes or negation."""

import re
import unicodedata

from sa_spec import zh
from sa_spec.band_phrases import BAND, CONNECTOR, INDEX, NAMED_PAIR, PAIR, REVIEW, ROLE
from sa_spec.models import Issue, Json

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


def refusal(text: str, code: str) -> str | None:
    if code not in {"number", "unknown", "scope", "split_number"}:
        return None
    raw = re.sub(r"\s+", "", unicodedata.normalize("NFKC", text)).lower()
    if not re.search(r"ndvi|植被指数|近红外|红光", raw):
        return None
    if code == "split_number":
        return zh.ERRORS[code]
    if re.match(r"^(?:请)?(?:不要|别|不用|不算)", raw):
        return zh.NDVI_STOPPED
    if re.search(r"两期|两景|ndwi|按地块|缓冲|测绘|再做", raw):
        return zh.NDVI_UNSUPPORTED
    return zh.NDVI_UNCLEAR


def partial_bands(raw: str) -> Json | None:
    """A role without a number stays unresolved, even next to a numbered role."""
    if re.fullmatch(
        rf"(?:麻烦你)?(?:请)?(?:帮我)?用(?:红光{CONNECTOR}近红外|近红外{CONNECTOR}红光){REQUEST}",
        raw,
    ):
        return {}
    if match := re.fullmatch(rf"(?:麻烦你)?(?:请)?(?:帮我)?用({BAND}),?{REQUEST}", raw):
        phrase = match[1]
    elif match := re.fullmatch(
        rf"{REQUEST},(?:({ROLE}){CONNECTOR}({BAND})|({BAND}){CONNECTOR}({ROLE}))", raw
    ):
        phrase = match[2] or match[3]
        if (match[1] or match[4]) in phrase:
            raise Issue("band_repeat")
    else:
        return None
    name = "red_band" if "红光" in phrase else "nir_band"
    return {name: int(re.findall(INDEX, phrase)[0])}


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
    if re.fullmatch(rf"(?:请?(?:帮我)?用{NAMED_PAIR},?{REQUEST}|{REQUEST},{NAMED_PAIR})", raw):
        return "ndvi", {"named_pair": True}
    if not reviewed and (partial := partial_bands(raw)) is not None:
        return "ndvi", partial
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
