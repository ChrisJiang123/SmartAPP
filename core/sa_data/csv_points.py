"""Read point tables without assuming an axis order or a coordinate system."""

import codecs
import csv
import hashlib
import io
import json
import math
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass

from sa_crs.plane import vector_base
from sa_spec import zh
from sa_spec.models import DetailedIssue, File, Issue, Json

from sa_data.encoded import binary
from sa_data.shp import EncodingChoice, encoding_sample

# Limits follow the archived point-table reader (site_columns and csv_reading).
MAX_LINE = 1024
MAX_COLUMNS = 64
MAX_NAME = 80
MAX_EXAMPLES = 8
# Archive B site_columns.read_points. Unlike survey pairs, the point reader includes the endpoints.
SITE_COORDINATE_LIMIT = 100_000_000
NUMBER = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?")


class CsvChoice(Issue):
    def __init__(self, kind: str, name: str, options: dict[str, str]):
        super().__init__(kind)
        self.choice: Json = {"kind": kind, "name": name, "options": options}


class RowErrors(Issue):
    def __init__(self, total: int, problems: list[str]):
        super().__init__("csv_rows")
        self.total = total
        self.examples = problems.copy()
        self.notices = problems.copy()
        if total > len(problems):
            self.notices.insert(0, zh.CSV_ROWS_TOTAL.format(total=total, shown=len(problems)))


def _normalize(name: str) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", name)).casefold()


def code(value: str) -> int:
    match = re.fullmatch(r"(?:epsg[:：]?)?([0-9]{4,5})", _normalize(value))
    if not match:
        raise Issue("csv_source")
    result = int(match[1])
    vector_base(result)
    return result


@dataclass(frozen=True)
class Columns:
    key: int
    east: int
    north: int
    crs: int | None
    kind: str


POINT_NAMES = ("id", "编号", "点号", "点编号", "pointid", "point_id", "站号")
AXES = (
    (
        "angular",
        ("lon", "lng", "longitude", "经度", "经度(度)"),
        ("lat", "latitude", "纬度", "纬度(度)"),
    ),
    (
        "linear",
        ("e", "east", "easting", "东坐标", "东坐标e", "东坐标e(米)", "东坐标(米)"),
        ("n", "north", "northing", "北坐标", "北坐标n", "北坐标n(米)", "北坐标(米)"),
    ),
    ("xy", ("x", "x坐标"), ("y", "y坐标")),
)


def _role(name: str) -> tuple[str, str]:
    label = _normalize(name)
    if label in POINT_NAMES:
        return "site_key", ""
    for kind, east, north in AXES:
        if kind != "xy" and (label in east or label in north):
            return ("site_east" if label in east else "site_north"), kind
    return "", ""


def _selected(names: list[str], file: File, crs: int | None) -> Columns:
    # Match exact stripped header text. Do not expose data rows as choices.
    available = [name for i, name in enumerate(names) if i != crs and _normalize(name) != "源坐标系"]
    if len(available) < 3 or file.xy_order:
        raise Issue("site_column")
    roles = {"site_key": file.site_key, "site_east": file.site_east, "site_north": file.site_north}
    units: set[str] = set()
    for role, name in roles.items():
        if name is not None:
            declared, unit = _role(name)
            if unit:
                units.add(unit)
            if name not in available or declared not in ("", role) or len(units) > 1:
                raise Issue("site_column")
            available.remove(name)
    selected: list[int] = []
    for role, name in roles.items():
        if name is None:
            choices = {}
            for field in available:
                declared, unit = _role(field)
                if declared in ("", role) and (not units or not unit or unit in units):
                    choices[field] = zh.SITE_OPTION.format(field=field)
            if not choices:
                raise Issue("site_column")
            raise CsvChoice(role, file.name, choices)
        selected.append(names.index(name))
    key, east, north = selected
    return Columns(key, east, north, crs, next(iter(units), "xy"))


def _columns(names: list[str], file: File, *, allow_site: bool = False) -> Columns:
    keys = [_normalize(s) for s in names]
    if (
        not 3 <= len(keys) <= MAX_COLUMNS
        or len(keys) != len(set(keys))
        or any(not s or not s.isprintable() or len(s) > MAX_NAME for s in names)
    ):
        raise Issue("csv_header")

    def find(*aliases: str) -> int | None:
        matches = [i for i, k in enumerate(keys) if k in aliases]
        if len(matches) > 1:
            raise Issue("csv_header")
        return matches[0] if matches else None

    # Source and destination together are the metadata of a table exported by this app.
    crs = find("epsg", "crs", "坐标系", "目标坐标系", "epsg编号")
    if crs is None:
        crs = find("源坐标系")
    if allow_site and any((file.site_key, file.site_east, file.site_north)):
        return _selected(names, file, crs)
    try:
        return _standard(find, file, crs)
    except Issue as exc:
        if allow_site and str(exc) == "csv_header":
            return _selected(names, file, crs)
        raise


def _standard(find: Callable[..., int | None], file: File, crs: int | None) -> Columns:
    key = find(*POINT_NAMES)
    pairs = [(kind, find(*east), find(*north)) for kind, east, north in AXES]
    present = [pair for pair in pairs if pair[1] is not None or pair[2] is not None]
    if key is None or len(present) != 1:
        raise Issue("csv_header")
    kind, e, n = present[0]
    if e is None or n is None:
        raise Issue("csv_header")
    if kind == "xy":
        if file.xy_order is None:
            raise CsvChoice("xy_order", file.name, zh.CSV_AXIS_OPTIONS)
        if file.xy_order == "NE":
            e, n = n, e
    return Columns(key, e, n, crs, kind)


def read_line(line: str) -> list[str]:
    if len(line) > MAX_LINE:
        raise Issue("length")
    try:
        return [field.strip() for field in next(csv.reader([line], strict=True))]
    except (csv.Error, StopIteration) as exc:
        raise Issue("quote") from exc


def encoding_preview(file: File, text: str) -> str:
    # Prefer the first three differing IDs, as in the archived point-table reader.
    # A coordinate or unrelated column must not accompany an identifier in the prompt.
    stream = io.StringIO(text, newline="")
    labels: list[str] = []
    other = ""
    try:
        header = read_line(stream.readline(MAX_LINE + 1))
        possible = [
            i
            for i, name in enumerate(header)
            if (name == file.site_key if file.site_key else _normalize(name) in POINT_NAMES)
        ]
        index = possible[0] if len(possible) == 1 else None
        other = next((v for v in header if not v.isascii()), "")
        while line := stream.readline(MAX_LINE + 1):
            if len(line) > MAX_LINE:
                break
            if line.isascii():
                continue
            row = read_line(line)
            if len(row) != len(header):
                continue
            if index is not None and not row[index].isascii() and row[index].isprintable():
                labels.append(row[index])
                if len(labels) == 3:
                    break
            if not other:
                other = next((v for v in row if not v.isascii()), "")
    except Issue:
        # A broken CSV record is diagnosed by the reader after the encoding is known.
        pass
    if labels:
        prefix = zh.CSV_SAMPLE_IDS.format(ids="")
        width = (60 - len(prefix) - len(labels) + 1) // len(labels)
        return prefix + "、".join(encoding_sample(v, width) for v in labels)
    if not other:
        first = re.search(r"[^\x00-\x7f]{1,60}", text)
        other = first[0] if first else ""
    return encoding_sample(other, 60)


def _exact_text(raw: bytes, codec: str) -> str | None:
    try:
        text = raw.decode(codec)
        if "\ufffd" in text or "\0" in text or text.encode(codec) != raw:
            return None
    except UnicodeError:
        return None
    return text


def decoding_failure(raw: bytes, codec: str | None) -> str:
    if b"\0" in raw:
        return zh.CSV_NUL
    marked = raw.startswith(codecs.BOM_UTF8)
    selected = "utf-8-sig" if marked else codec
    if selected:
        try:
            if "\ufffd" in raw.decode(selected):
                return zh.CSV_LOSS
        except UnicodeError:
            pass
    if marked:
        return zh.CSV_BOM_INVALID
    if codec:
        return zh.CSV_CODEC_INVALID.format(encoding=codec.upper())
    return zh.ERRORS["csv_encoding"]


def decode_table(file: File) -> tuple[str, str]:
    try:
        raw = binary(file.content)
    except ValueError as exc:
        raise Issue("csv_encoding") from exc
    # The UTF-32 LE signature starts with the UTF-16 LE signature.
    if raw.startswith((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE)):
        raise DetailedIssue("csv_encoding", zh.CSV_WIDE.format(encoding="UTF-32"))
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        raise DetailedIssue("csv_encoding", zh.CSV_WIDE.format(encoding="UTF-16"))
    codecs_to_test = [file.codec] if file.codec else ["utf-8", "gbk", "gb18030"]
    if raw.startswith(codecs.BOM_UTF8):
        if file.codec and file.codec != "utf-8":
            raise DetailedIssue("csv_encoding", zh.CSV_BOM_CONFLICT.format(encoding=file.codec.upper()))
        codecs_to_test = ["utf-8-sig"]
    candidates: dict[str, str] = {}
    for codec in codecs_to_test:
        text = _exact_text(raw, codec)
        if text is not None and text not in candidates.values():
            candidates[codec] = text
    if not candidates:
        raise DetailedIssue("csv_encoding", decoding_failure(raw, file.codec))
    if len(candidates) > 1:
        # A readable set of recognised column names can disambiguate a garbled header.
        plausible = {}
        for codec, text in candidates.items():
            try:
                first = io.StringIO(text, newline="").readline(MAX_LINE + 1)
                _columns(read_line(first), file)
            except CsvChoice:
                pass
            except Issue:
                continue
            plausible[codec] = text
        if len(plausible) == 1:
            return next(iter(plausible.items()))
        variants = plausible or candidates
        examples = {codec: encoding_preview(file, text) for codec, text in variants.items()}
        raise EncodingChoice(file.name, examples)
    return next(iter(candidates.items()))


def alternate_reading(file: File, encoding: str, text: str) -> str:
    # Preserve a choice after the prompt disappears. A BOM rules out other encodings.
    if not file.codec or encoding == "utf-8-sig" or text.isascii():
        return ""
    other = "gb18030" if encoding == "utf-8" else "utf-8"
    alternate = _exact_text(text.encode(encoding), other)
    if alternate is None or alternate == text:
        return ""
    return zh.CSV_ALTERNATE_READING.format(other=other.upper())


def coordinate(value: str, field: str) -> float:
    if not NUMBER.fullmatch(value):
        raise DetailedIssue("coordinate", zh.CSV_DECIMAL.format(field=field))
    parsed = float(value)
    if not math.isfinite(parsed):
        raise DetailedIssue("coordinate", zh.CSV_FINITE.format(field=field))
    return parsed


def site_coordinate(value: str, field: str) -> float:
    number = coordinate(value, field)
    if abs(number) > SITE_COORDINATE_LIMIT:
        raise DetailedIssue("coordinate", zh.SITE_RANGE.format(field=field, limit=SITE_COORDINATE_LIMIT))
    return number


def row_detail(line: int, exc: Issue) -> str:
    reason = exc.notice if isinstance(exc, DetailedIssue) else zh.CSV_ISSUES[str(exc)]
    return zh.CSV_DETAIL.format(line=line, reason=reason)


def field_label(name: str, position: int) -> str:
    # Custom headings may contain project and client identifiers. Only use
    # conventional terms in diagnostics, even when a manual mapping is present.
    known = _normalize(name)
    standard = known in POINT_NAMES or any(known in east or known in north for _, east, north in AXES)
    if not standard and known not in zh.CSV_PUBLIC_FIELDS:
        return zh.CSV_POSITION.format(column=position + 1)
    return zh.CSV_FIELD_POSITION.format(field=name, columns=position + 1)


def text_digest(name: str, text: str) -> Json:
    # Keep every original quote, line ending and digit. The file BOM belongs to the raw hash.
    data = text.encode("utf-8")
    return {"name": name, "utf8Bytes": len(data), "utf8Sha256": hashlib.sha256(data).hexdigest()}


def pair_reading(file: File, decoded: tuple[str, str]) -> Json:
    encoding, text = decoded
    return text_digest(file.name, text) | {"encoding": encoding}


class PointDigest:
    """Hash the archive's three text columns with no BOM or final newline."""

    def __init__(self) -> None:
        self._digest = hashlib.sha256(b"id,x,y")
        self._length = len(b"id,x,y")
        self._line = io.StringIO(newline="")
        self._writer = csv.writer(self._line, lineterminator="\n")

    def add(self, key: str, east: str, north: str) -> None:
        self._line.seek(0)
        self._line.truncate()
        self._writer.writerow((key, east, north))
        data = self._line.getvalue().removesuffix("\n").encode()
        self._digest.update(b"\n")
        self._digest.update(data)
        self._length += len(data) + 1

    def record(self, name: str, text: str) -> Json:
        return {
            **text_digest(name, text),
            "normalizedBytes": self._length,
            "normalizedSha256": self._digest.hexdigest(),
        }


def convert(
    file: File,
    decoded: tuple[str, str] | None = None,
    *,
    allow_site: bool = False,
    readings: list[Json] | None = None,
    digests: list[Json] | None = None,
) -> tuple[File, str]:
    encoding, text = decoded or decode_table(file)
    stream = io.StringIO(text, newline="")
    try:
        header = read_line(stream.readline(MAX_LINE + 1))
    except Issue as exc:
        raise Issue("csv_header") from exc
    columns = _columns(header, file, allow_site=allow_site)
    epsg = file.source_epsg
    if epsg is not None:
        vector_base(epsg)
    labels = [field_label(name, i) for i, name in enumerate(header)]
    features: list[Json] = []
    seen: dict[str, int] = {}
    problems: list[str] = []
    failures = 0
    digest = PointDigest() if digests is not None else None
    for line_no, line in enumerate(stream, 2):
        try:
            row = read_line(line)
            if len(row) != len(header):
                raise DetailedIssue("width", zh.CSV_WIDTH.format(actual=len(row), expected=len(header)))
            key = row[columns.key]
            if not key or len(key) > MAX_NAME or not key.isprintable():
                raise DetailedIssue("id", zh.CSV_ID.format(field=labels[columns.key], limit=MAX_NAME))
            if key in seen:
                raise DetailedIssue(
                    "duplicate", zh.CSV_DUPLICATE.format(fields=labels[columns.key], first=seen[key])
                )
            coords = [site_coordinate(row[j], labels[j]) for j in (columns.east, columns.north)]
            if columns.crs is not None:
                try:
                    current = code(row[columns.crs])
                except Issue as exc:
                    raise DetailedIssue(
                        "code", zh.CSV_UNKNOWN.format(field=labels[columns.crs])
                    ) from exc
                if epsg is not None and epsg != current:
                    raise DetailedIssue(
                        "code", zh.CSV_CONFLICT.format(field=labels[columns.crs], epsg=epsg)
                    )
                epsg = current
            seen[key] = line_no
            if digest is not None:
                digest.add(key, row[columns.east], row[columns.north])
            features.append(
                {
                    "type": "Feature",
                    "id": key,
                    "geometry": {"type": "Point", "coordinates": coords},
                    "properties": dict(zip(header, row, strict=True)),
                }
            )
        except Issue as exc:
            failures += 1
            if len(problems) < MAX_EXAMPLES:
                problems.append(row_detail(line_no, exc))
    if failures:
        raise RowErrors(failures, problems)
    if not features:
        raise Issue("empty")
    if epsg is None:
        options = (
            {"4490": "EPSG:4490 · CGCS2000", "4326": "EPSG:4326 · WGS 84"}
            if columns.kind == "angular"
            else {}
        )
        raise CsvChoice("source_epsg", file.name, options)
    if columns.kind != "xy" and (columns.kind == "angular") != (epsg in (4490, 4326)):
        raise Issue("csv_units")
    geo = {
        "type": "FeatureCollection",
        "features": features,
        "crs": {"type": "name", "properties": {"name": f"EPSG:{epsg}"}},
    }
    note = zh.CSV_LOAD.format(
        name=file.name,
        encoding=encoding.upper(),
        code=epsg,
        key=header[columns.key],
        east=header[columns.east],
        north=header[columns.north],
    )
    unused = len(header) - 3 - int(columns.crs is not None)
    if unused:
        note += zh.CSV_IGNORED.format(count=unused)
    note += alternate_reading(file, encoding, text)
    if digest is not None and digests is not None:
        digests.append(digest.record(file.name, text))
    if readings is not None:
        readings.append(
            {
                "name": file.name,
                "sha256": hashlib.sha256(text.encode(encoding)).hexdigest(),
                "encoding": encoding,
                "count": len(features),
                "ignored": unused,
                "epsg": epsg,
                "key": header[columns.key],
                "east": header[columns.east],
                "north": header[columns.north],
                "crsColumn": header[columns.crs] if columns.crs is not None else None,
            }
        )
    return File(name=file.name, content=json.dumps(geo, ensure_ascii=False, allow_nan=False)), note
