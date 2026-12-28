"""Read a Shapefile as an in-memory group. No extraction, remote paths or DBF writes."""

import base64
import json
from datetime import date
from io import BytesIO
from pathlib import PurePath
from struct import error as StructError

import shapefile as sf  # type: ignore[import-untyped]
from pyproj import CRS
from pyproj.exceptions import CRSError
from sa_crs.plane import to_geo
from sa_spec import zh
from sa_spec.models import File, Issue, Json

SUFFIXES = {".shp", ".dbf", ".prj", ".shx", ".cpg"}
CODECS = {
    "65001": "utf-8",
    "utf8": "utf-8",
    "utf-8": "utf-8",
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


def sample(data: Json) -> str:
    for feature in data["features"]:
        for key, value in feature["properties"].items():
            display = f"{key} = {value}"
            if not display.isascii():
                return display[:64]
    return ""


def decode(group: dict[str, File]) -> tuple[File, str]:
    if not {".dbf", ".prj", ".shp"}.issubset(group):
        raise Issue("parts")
    source = group[".shp"]
    try:
        parts = {key: base64.b64decode(f.content, validate=True) for key, f in group.items()}
        code = CRS.from_wkt(parts[".prj"].decode("utf-8-sig")).to_epsg()
        if code is None:
            raise Issue("crs")
        to_geo(code)
        cpg = parts.get(".cpg", b"").decode("utf-8-sig").strip().lower()
        declared = source.codec or CODECS.get(cpg)
        if cpg and not declared:
            raise Issue("encoding")
        candidates = {}
        for codec in [declared] if declared else ["utf-8", "gbk"]:
            try:
                candidates[codec] = read_group(parts, codec)
            except (UnicodeDecodeError, sf.dbfFileException):
                continue
        if not candidates:
            raise Issue("encoding")
        codec, obj = next(iter(candidates.items()))
        if any(data != obj for data in candidates.values()):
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


def normalize(files: list[File]) -> tuple[list[File], list[str]]:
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
        item, notice = decode(group)
        layers.append(item)
        notes.append(notice)
    if len(layers) > 2:
        raise Issue("files")
    return layers, notes
