"""Read a Shapefile as an in-memory group. No extraction, remote paths or DBF writes."""

import json
from datetime import date
from io import BytesIO
from pathlib import PurePath
from struct import error as StructError

import shapefile as sf  # type: ignore[import-untyped]
from pyproj import CRS
from pyproj.exceptions import CRSError
from sa_crs.plane import vector_base
from sa_spec import zh
from sa_spec.models import File, Issue, Json

from sa_data.encoded import binary
from sa_data.shape_index import check_index

SUFFIXES = {".shp", ".dbf", ".prj", ".shx", ".cpg"}
CODECS = {
    "65001": "utf-8",
    "utf8": "utf-8",
    "utf-8": "utf-8",
    "gb18030": "gb18030",
    "gbk": "gbk",
    "936": "gbk",
    "cp936": "gbk",
}


class EncodingChoice(Issue):
    def __init__(self, name: str, choices: dict[str, str]):
        super().__init__("encoding")
        self.name = name
        self.choices = choices


def read_group(parts: dict[str, bytes], codec: str) -> Json:
    with sf.Reader(
        shp=BytesIO(parts[".shp"]),
        dbf=BytesIO(parts[".dbf"]),
        shx=BytesIO(parts[".shx"]) if ".shx" in parts else None,
        strict=True,
        encoding=codec,
        encodingErrors="strict",
    ) as reader:
        if reader.shapeType not in (1, 3, 5, 8):
            raise Issue("geometry")
        fields = [field.name for field in reader.fields[1:]]
        if len(fields) != len(set(fields)):
            raise Issue("fields")
        result: Json = reader.__geo_interface__
        if len(result["features"]) != len(reader) or len(reader.shapes()) != len(reader):
            raise Issue("parts")
        return result


def encoding_sample(text: str, width: int) -> str:
    """Keep the first non-ASCII characters in view even in a wide field."""
    text = text.strip()
    if len(text) <= width:
        return text
    first = next((i for i, c in enumerate(text) if not c.isascii()), 0)
    start = max(0, first - 12)
    prefix = "…" if start else ""
    end = start + width - len(prefix)
    if end < len(text):
        return prefix + text[start : end - 1] + "…"
    return prefix + text[start:]


def sample(data: Json) -> str:
    for feature in data["features"]:
        for key, value in feature["properties"].items():
            display = f"{key} = {value}"
            if not display.isascii():
                prefix = f"{key} = "
                if prefix.isascii() and len(prefix) < 32:
                    return prefix + encoding_sample(str(value), 64 - len(prefix))
                return encoding_sample(display, 64)
    return ""


def decode(group: dict[str, File], *, readings: list[Json] | None = None) -> tuple[File, str]:
    if not {".dbf", ".prj", ".shp"}.issubset(group):
        raise Issue("parts")
    source = group[".shp"]
    try:
        parts = {key: binary(f.content) for key, f in group.items()}
        check_index(parts[".shp"], parts.get(".shx"))
        code = CRS.from_wkt(parts[".prj"].decode("utf-8-sig")).to_epsg()
        if code is None:
            raise Issue("crs")
        vector_base(code)
        cpg = parts.get(".cpg", b"").decode("utf-8-sig").strip().lower()
        declared = source.codec or CODECS.get(cpg)
        if cpg and not declared:
            raise Issue("encoding")
        candidates: dict[str, Json] = {}
        for codec in [declared] if declared else ["utf-8", "gbk", "gb18030"]:
            try:
                data = read_group(parts, codec)
                if data not in candidates.values():
                    candidates[codec] = data
            except (UnicodeDecodeError, sf.dbfFileException):
                continue
        if not candidates:
            raise Issue("encoding")
        codec, obj = next(iter(candidates.items()))
        if len(candidates) > 1:
            raise EncodingChoice(source.name, {key: sample(v) for key, v in candidates.items()})
        obj["crs"] = {"type": "name", "properties": {"name": f"EPSG:{code}"}}

        def convert(v: object) -> str:
            if isinstance(v, date):
                return v.isoformat()
            raise Issue("fields")

        file = File(
            name=source.name,
            content=json.dumps(obj, ensure_ascii=False, allow_nan=False, default=convert),
        )
        if readings is not None:
            readings.append(
                {
                    "name": source.name,
                    "encoding": codec,
                    "origin": "user" if source.codec else "cpg" if cpg else "detected",
                    "count": len(obj["features"]),
                    "epsg": code,
                    "parts": sorted(item.name for item in group.values()),
                }
            )
        if cpg and source.codec and CODECS.get(cpg) != source.codec:
            label = CODECS.get(cpg)
            return file, zh.SHP_OVERRIDE.format(
                name=source.name, codec=codec.upper(), label=label.upper() if label else zh.SHP_UNKNOWN
            )
        return file, zh.ENCODED.format(name=source.name, codec=codec.upper())
    except Issue:
        raise
    except CRSError as exc:
        raise Issue("crs") from exc
    except (
        sf.ShapefileException,
        ValueError,
        StructError,
        TypeError,
        KeyError,
        IndexError,
        OSError,
        AttributeError,
        OverflowError,
    ) as exc:
        raise Issue("parts") from exc


def normalize(files: list[File], *, readings: list[Json] | None = None) -> tuple[list[File], list[str]]:
    groups: dict[str, dict[str, File]] = {}
    layers = []
    notes = []
    for file in files:
        path = PurePath(file.name)
        ext = path.suffix.lower()
        if ext not in SUFFIXES:
            layers.append(file)
            continue
        group = groups.setdefault(path.stem.casefold(), {})
        if ext in group:
            raise Issue("parts")
        group[ext] = file
    for group in groups.values():
        item, notice = decode(group, readings=readings)
        layers.append(item)
        notes.append(notice)
    if len(layers) > 2:
        raise Issue("files")
    return layers, notes
