"""Read GeoPackage metadata in an isolated in-memory SQLite database."""

import hashlib
import math
import re
import sqlite3
import struct
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from typing import Any, Literal, NamedTuple, NotRequired, TypedDict

import shapely as sh  # type: ignore[import-untyped]
from pyproj import CRS
from pyproj.exceptions import CRSError
from sa_crs.plane import vector_base
from sa_spec import zh
from sa_spec.models import DetailedIssue, File, GpkgQuery, Issue, Json, Reply
from shapely.geometry import MultiPolygon, Polygon  # type: ignore[import-untyped]

from sa_data import memory
from sa_data.bands import MAX_BLOCK
from sa_data.encoded import binary, decode_blocks, decoded_size
from sa_data.formats import IdentifierTypeError, InvalidIdentifier, check_id
from sa_data.parcel_geometry import topology


class Problem(DetailedIssue):
    def __init__(self, notice: str):
        super().__init__("gpkg_input", notice)


MAX_LAYERS = 64
MAX_FIELDS = 256
CORE = {"gpkg_contents", "gpkg_geometry_columns", "gpkg_spatial_ref_sys"}


class FieldInfo(TypedDict):
    name: str
    type: str
    primary: bool


class LayerInfo(TypedDict):
    """未通过登记检查的图层也要返回名称和问题，供用户重新选择。"""

    name: str
    geometry: str | None
    column: str | None
    epsg: int | None
    fields: list[FieldInfo]
    extent: list[float] | None
    issues: list[str]
    srs_id: NotRequired[int | None]
    id_fields: NotRequired[list[str]]


class Catalog(TypedDict):
    sha256: str
    source: int | None
    layers: list[LayerInfo]
    candidates: int


def _name(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > 256 or not value.isprintable():
        raise Problem(zh.GPKG_NAME)
    return value


def _columns(db: sqlite3.Connection, table: str) -> list[sqlite3.Row]:
    rows = db.execute(
        "SELECT name,type,pk,hidden FROM pragma_table_xinfo(?, 'main') LIMIT ?",
        (table, MAX_FIELDS + 1),
    ).fetchall()
    if not rows or len(rows) > MAX_FIELDS:
        raise Problem(zh.GPKG_COLUMNS.format(MAX_FIELDS=MAX_FIELDS))
    return rows


def _crs(db: sqlite3.Connection, srs_id: int, has_wkt2: bool) -> tuple[int | None, str | None]:
    # srs_id 是文件内键，不能直接当作 EPSG 代码。
    fields = "organization, organization_coordsys_id, definition"
    if has_wkt2:
        fields += ", definition_12_063"
    refs = db.execute(
        f"SELECT {fields} FROM gpkg_spatial_ref_sys WHERE srs_id=? LIMIT 2", (srs_id,)
    ).fetchall()
    if len(refs) != 1:
        return None, zh.GPKG_NO_CRS
    authority, code, *definitions = refs[0]
    if str(authority).upper() != "EPSG" or type(code) is not int or not 1000 <= code <= 999999:
        return None, zh.GPKG_NO_EPSG
    try:
        crs = CRS.from_epsg(code)
        valid = False
        for wkt in definitions:
            if wkt is None or (isinstance(wkt, str) and wkt.strip().lower() in ("", "undefined")):
                continue
            if (
                not isinstance(wkt, str)
                or len(wkt) > 65536
                # GDAL WKT1 omits projected axis order for some CGCS2000 strips.
                # Accept that precise registry encoding, never an EPSG string alone.
                or (
                    wkt != crs.to_wkt(version="WKT1_GDAL")
                    and not CRS.from_wkt(wkt).equals(crs, ignore_axis_order=True)
                )
            ):
                return code, zh.GPKG_MISMATCH
            valid = True
        if not valid:
            return code, zh.GPKG_UNVERIFIED
    except CRSError:
        return code, zh.GPKG_UNKNOWN_CRS
    try:
        vector_base(code)
    except Issue:
        return code, zh.GPKG_UNSUPPORTED
    return code, None


def _layer(
    db: sqlite3.Connection, tables: set[str], entry: sqlite3.Row, source: int | None, has_wkt2: bool
) -> LayerInfo:
    name = _name(entry["table_name"])
    issues: list[str] = []
    result: LayerInfo = {
        "name": name,
        "geometry": None,
        "column": None,
        "epsg": None,
        "fields": [],
        "extent": None,
        "issues": issues,
    }
    if name not in tables or name.lower().startswith(("gpkg_", "sqlite_")):
        issues.append(zh.GPKG_TABLE)
        return result
    registrations = db.execute(
        "SELECT column_name,geometry_type_name,srs_id,z,m FROM gpkg_geometry_columns WHERE table_name=? LIMIT 2",
        (name,),
    ).fetchall()
    if len(registrations) != 1:
        issues.append(zh.GPKG_REGISTRATION)
        return result
    geom, kind, srs, z, m = registrations[0]
    geom = _name(geom)
    kind = _name(kind).upper()
    result["geometry"] = kind
    result["column"] = geom
    result["srs_id"] = srs if type(srs) is int else None
    if kind not in {"POLYGON", "MULTIPOLYGON"}:
        issues.append(zh.GPKG_POLYGON)
    if (z, m) != (0, 0):
        issues.append(zh.GPKG_XY)
    columns = _columns(db, name)
    if not any(c["name"] == geom and c["type"].upper() == kind and not c["hidden"] for c in columns):
        issues.append(zh.GPKG_GEOMETRY_COLUMN)
    keys = [c for c in columns if c["pk"]]
    if len(keys) != 1 or keys[0]["type"].upper() != "INTEGER":
        issues.append(zh.GPKG_PRIMARY)
    for c in columns:
        if c["name"] != geom and not c["hidden"]:
            result["fields"].append(
                {
                    "name": _name(c["name"]),
                    "type": _name(c["type"] or zh.GPKG_UNSPECIFIED),
                    "primary": bool(c["pk"]),
                }
            )
    result["id_fields"] = [
        f["name"]
        for f in result["fields"]
        if re.fullmatch(r"TEXT(?:\(\d+\))?|TINYINT|SMALLINT|MEDIUMINT|INT|INTEGER", f["type"].upper())
    ]
    if type(srs) is not int or entry["srs_id"] != srs:
        issues.append(zh.GPKG_SRS_ID)
    else:
        code, problem = _crs(db, srs, has_wkt2)
        result["epsg"] = code
        if problem:
            issues.append(problem)
        elif source is not None and code != source:
            issues.append(zh.GPKG_SOURCE.format(source=source))
    extent = [entry[x] for x in ("min_x", "min_y", "max_x", "max_y")]
    if any(x is not None for x in extent):
        if (
            not all(isinstance(x, (int, float)) and math.isfinite(x) for x in extent)
            or extent[0] > extent[2]
            or extent[1] > extent[3]
        ):
            issues.append(zh.GPKG_EXTENT)
        else:
            result["extent"] = extent
    return result


def _catalog(db: sqlite3.Connection, source: int | None) -> list[LayerInfo]:
    tables = {
        row[0]
        for row in db.execute(
            "SELECT name FROM main.sqlite_schema WHERE type='table' AND upper(sql) LIKE 'CREATE TABLE %'"
        )
    }
    if not CORE.issubset(tables):
        raise Problem(zh.GPKG_DIRECTORY)
    has_wkt2 = any(c["name"] == "definition_12_063" for c in _columns(db, "gpkg_spatial_ref_sys"))
    rows = db.execute(
        """SELECT table_name,srs_id,min_x,min_y,max_x,max_y FROM gpkg_contents
        WHERE data_type='features' ORDER BY table_name LIMIT ?""",
        (MAX_LAYERS + 1,),
    ).fetchall()
    if not rows:
        raise Problem(zh.GPKG_EMPTY)
    if len(rows) > MAX_LAYERS:
        raise Problem(zh.GPKG_LAYER_LIMIT.format(MAX_LAYERS=MAX_LAYERS))
    if len({_name(r["table_name"]).casefold() for r in rows}) != len(rows):
        raise Problem(zh.GPKG_DUPLICATE)
    return [_layer(db, tables, row, source, has_wkt2) for row in rows]


@contextmanager
def _open(raw: bytes | bytearray) -> Iterator[sqlite3.Connection]:
    if raw[:16] != b"SQLite format 3\x00" or raw[68:72] != b"GPKG":
        raise Problem(zh.GPKG_FILE)
    page_size = int.from_bytes(raw[16:18], "big")
    if page_size == 1:
        page_size = 65536
    if page_size < 512 or page_size & (page_size - 1) or len(raw) % page_size:
        raise Problem(zh.GPKG_PAGE)
    pages = int.from_bytes(raw[28:32], "big")
    if pages and raw[24:28] == raw[92:96] and pages * page_size != len(raw):
        raise Problem(zh.GPKG_SIZE)
    if raw[18:20] != b"\x01\x01":
        raise Problem(zh.GPKG_WAL)
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            db.setconfig(sqlite3.SQLITE_DBCONFIG_DEFENSIVE, True)
            db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_BLOCK)
            db.deserialize(raw)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA temp_store=MEMORY")
            budget = iter(range(5000))
            db.set_progress_handler(lambda: next(budget, None) is None, 1000)
            yield db
    except (sqlite3.Error, UnicodeError, OverflowError):
        raise Problem(zh.GPKG_BUDGET) from None


def inspect(raw: bytes | bytearray, source: int | None) -> Catalog:
    with _open(raw) as db:
        layers = _catalog(db, source)
    return {
        "sha256": hashlib.sha256(raw).hexdigest(),
        "source": source,
        "layers": layers,
        "candidates": sum(not item["issues"] for item in layers),
    }


def raw_bytes(file: File) -> bytes | bytearray:
    if not file.name.lower().endswith(".gpkg"):
        raise Issue("files")
    try:
        if len(file.content) <= MAX_BLOCK // 3 * 4:
            return binary(file.content)
        size = decoded_size(file.content)
        if size <= MAX_BLOCK:
            return binary(file.content)
        # Beyond the fixed single-block workspace, reserve a decoded image
        # and SQLite's private copy. Geometry storage is checked per layer.
        needed = size * 2
        free = memory.available()
        if needed > free:
            raise Problem(zh.GPKG_OPEN_MEMORY.format(needed=needed, free=free))
        return decode_blocks(file.content)
    except Problem:
        raise
    except (MemoryError, OSError) as exc:
        raise Problem(zh.GPKG_OPEN_UNKNOWN) from exc
    except ValueError as exc:
        raise Problem(zh.GPKG_FILE) from exc


def summary(info: Catalog) -> str:
    message = zh.GPKG_SUMMARY.format(count=len(info["layers"]), candidates=info["candidates"])
    if len(info["layers"]) != 1:
        return message
    item = info["layers"][0]
    if item["issues"]:
        return message
    message += zh.GPKG_REGISTERED.format(name=item["name"], code=item["epsg"])
    extent = item["extent"]
    if extent:
        message += zh.GPKG_REGISTERED_BOUNDS.format(*(format(v, ".10g") for v in extent))
    return message


def describe_layer(item: LayerInfo) -> str:
    parts = [item["name"]]
    if item["geometry"]:
        parts.append(item["geometry"])
    if item["epsg"]:
        parts.append(f"EPSG:{item['epsg']}")
    if item["issues"]:
        parts.extend(item["issues"])
    elif item.get("id_fields"):
        parts.append(zh.GPKG_FIELDS.format(fields="、".join(item["id_fields"])))
    return " · ".join(parts)


def overview(file: File) -> Json:
    try:
        info = inspect(raw_bytes(file), None)
    except DetailedIssue as exc:
        return {"name": file.name, "issues": [str(exc)], "detail": exc.notice}
    rows = info["layers"]
    return {
        "name": file.name,
        "issues": ["gpkg_layer"] if any(r["issues"] for r in rows) else [],
        "summary": summary(info),
        "notes": [describe_layer(r) for r in rows],
    }


def catalog(q: GpkgQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    if len(files) != 1:
        raise Issue("files")
    step(0)
    info = inspect(raw_bytes(files[0]), q.source)
    step(1)
    return Reply(
        outcome="unchanged",
        result={"catalog": info, "summary": summary(info)},
        notices=[describe_layer(r) for r in info["layers"]],
    )


def _identifier(name: str) -> str:
    # 标识符必须从已核对的目录中选取，双写内部引号。
    return '"' + name.replace('"', '""') + '"'


def _contains(outer: tuple[float, ...] | list[float], inner: tuple[float, ...]) -> bool:
    w, s, e, n = outer
    return (
        all(math.isfinite(v) for v in outer)
        and w <= inner[0]
        and s <= inner[1]
        and e >= inner[2]
        and n >= inner[3]
    )


def _geometry(blob: object, layer: LayerInfo, row: int) -> tuple[Any, bool]:
    if not isinstance(blob, bytes) or len(blob) < 13 or blob[:3] != b"GP\x00":
        raise Problem(zh.GPKG_HEADER.format(row=row))
    flags = blob[3]
    # 标准、非空、二维，只允许无包络或 XY 包络。几何范围由坐标重算。
    if flags not in (0, 1, 2, 3):
        raise Problem(zh.GPKG_FLAGS.format(row=row))
    order: Literal["little", "big"] = "little" if flags & 1 else "big"
    if int.from_bytes(blob[4:8], order, signed=True) != layer["srs_id"]:
        raise Problem(zh.GPKG_GEOMETRY_SRS.format(row=row))
    start = 40 if flags & 2 else 8
    if len(blob) < start + 5:
        raise Problem(zh.GPKG_HEADER.format(row=row))
    payload = blob[start:]
    try:
        geom = sh.from_wkb(payload)
    except sh.errors.GEOSException:
        raise Problem(zh.GPKG_UNREADABLE.format(row=row)) from None
    if (
        not isinstance(geom, (Polygon, MultiPolygon))
        or geom.geom_type.upper() != layer["geometry"]
        or sh.get_coordinate_dimension(geom) != 2
        or len(sh.to_wkb(geom)) != len(payload)
    ):
        raise Problem(zh.GPKG_GEOMETRY_TYPE.format(row=row))
    if geom.is_empty:
        raise Problem(zh.GPKG_EMPTY_FACE.format(row=row))
    parts = geom.geoms if isinstance(geom, MultiPolygon) else (geom,)
    for part_index, part in enumerate(parts, 1):
        if part.is_empty:
            raise Problem(zh.GPKG_EMPTY_PART.format(row=row, part=part_index))
        for ring_index, interior in enumerate(part.interiors, 1):
            if interior.is_empty:
                raise Problem(zh.GPKG_EMPTY_RING.format(row=row, part=part_index, ring=ring_index))
    if not geom.is_valid:
        raise Problem(zh.GPKG_TOPOLOGY.format(row=row, reason=topology(geom)))
    if not math.isfinite(geom.area) or geom.area <= 0:
        raise Problem(zh.GPKG_GEOMETRY_TYPE.format(row=row))
    if flags & 2:
        west, east, south, north = struct.unpack_from("<4d" if flags & 1 else ">4d", blob, 8)
        return geom, _contains((west, south, east, north), geom.bounds)
    return geom, True


def verify_uncovered(
    raw: bytes, code: int, records: list[tuple[str, Any]], coverage: bool = False
) -> None:
    """A correct area alone cannot distinguish displaced polygons or lost holes."""
    try:
        with _open(raw) as db:
            if (
                db.execute("PRAGMA quick_check").fetchone()[0] != "ok"
                or db.execute("PRAGMA foreign_key_check").fetchone()
            ):
                raise Issue("gpkg")
            layers = _catalog(db, code)
            if len(layers) != 1:
                raise Issue("gpkg")
            layer = layers[0]
            name = "coverage" if coverage else "uncovered"
            expected = sh.total_bounds([g for _, g in records]).tolist() if records else None
            if (
                layer["issues"]
                or layer["epsg"] != code
                or layer.get("srs_id") != code
                or layer["name"] != name
                or layer["column"] != "geom"
                or layer["geometry"] != "MULTIPOLYGON"
                or layer["extent"] != expected
            ):
                raise Issue("gpkg")
            seen: set[str] = set()
            cursor = db.execute(f"SELECT parcel_id,geom,area_m2 FROM main.{name} ORDER BY fid")
            for i, ((key, original), (label, blob, area)) in enumerate(
                zip(records, cursor, strict=True), 1
            ):
                shape, inside = _geometry(blob, layer, i)
                w, s, e, n = shape.bounds
                if (
                    key != label
                    or key in seen
                    or not inside
                    or blob[3] != 3
                    or struct.unpack_from("<4d", blob, 8) != (w, e, s, n)
                    or original.area != area
                    or shape.area != area
                    or not sh.equals_exact(original, shape, 0)
                ):
                    raise Issue("gpkg")
                seen.add(key)
    except (Problem, ValueError, sh.errors.GEOSException) as exc:
        raise Issue("gpkg") from exc


def _feature_rows(
    db: sqlite3.Connection, table: str, key: str, geom: str, pk: str
) -> Iterator[sqlite3.Row]:
    count = int(db.execute(f"SELECT count(*) FROM main.{table}").fetchone()[0])
    if not count:
        raise Problem(zh.GPKG_NO_PARCELS)
    page_size = int(db.execute("PRAGMA page_size").fetchone()[0])
    database = page_size * int(db.execute("PRAGMA page_count").fetchone()[0])
    # Budget the retained geometry, identifiers and batch workspace. See the
    # GeoPackage measurements in the migration report, not a feature limit.
    estimate = database * 4 + count * 4096
    try:
        free = memory.available()
    except OSError as exc:
        raise Problem(zh.GPKG_MEMORY_UNKNOWN) from exc
    if estimate > free:
        raise Problem(zh.GPKG_MEMORY.format(needed=estimate, free=free))
    rows = db.execute(f"SELECT {key},{geom} FROM main.{table} ORDER BY {pk}")
    batch = max(1, page_size * count // database)
    while block := rows.fetchmany(batch):
        yield from block


class GpkgChoice(Exception):
    def __init__(self, file: File, names: list[str], layer: str | None = None):
        kind = "gpkg_id" if layer else "gpkg_layer"
        template = zh.GPKG_ID_OPTION if layer else zh.GPKG_LAYER_OPTION
        self.choice: Json = {
            "kind": kind,
            "name": file.name,
            "layer": layer,
            "options": {name: template.format(value=name) for name in names},
        }


class PackageSource(NamedTuple):
    layer: str
    field: str
    order_by: str
    trimmed_rows: set[int]


def read_parcels(file: File) -> tuple[int, list[str], list[Any], list[str], str, PackageSource]:
    with _open(raw_bytes(file)) as db:
        layers = _catalog(db, None)
        eligible = [v for v in layers if not v["issues"]]
        if file.gpkg_layer is None:
            if not eligible:
                raise Problem(zh.GPKG_INVALID_LAYER + " ".join(layers[0]["issues"]))
            if len(eligible) != 1:
                raise GpkgChoice(file, [v["name"] for v in eligible])
            layer = eligible[0]
        else:
            selected = next((v for v in layers if v["name"] == file.gpkg_layer), None)
            if selected is None:
                raise Problem(zh.GPKG_LAYER_NOT_FOUND)
            if selected["issues"]:
                raise Problem(zh.GPKG_INVALID_LAYER + " ".join(selected["issues"]))
            layer = selected
        if not layer["column"] or not layer["epsg"]:
            raise Problem(zh.GPKG_GEOMETRY_COLUMN)
        fields = layer.get("id_fields", [])
        if not fields:
            raise Problem(zh.GPKG_ID_FIELD)
        if file.gpkg_id is None:
            raise GpkgChoice(file, fields, layer["name"])
        if file.gpkg_id not in fields:
            raise Problem(zh.GPKG_ID_FIELD)
        primary = next(f["name"] for f in layer["fields"] if f["primary"])
        table, key, geom, pk = map(_identifier, (layer["name"], file.gpkg_id, layer["column"], primary))
        rows = _feature_rows(db, table, key, geom, pk)
        seen: dict[str, int] = {}
        geometries: list[Any] = []
        trimmed_rows: set[int] = set()
        mismatches: list[int] = []
        for i, (value, blob) in enumerate(rows, 1):
            try:
                key_text = check_id(value)
            except (IdentifierTypeError, InvalidIdentifier) as exc:
                raise DetailedIssue(
                    "gpkg_identifier",
                    zh.GPKG_BAD_ID.format(layer=layer["name"], field=file.gpkg_id, row=i),
                ) from exc
            if key_text in seen:
                raise DetailedIssue(
                    "gpkg_identifier",
                    zh.GPKG_REPEATED_ID.format(
                        layer=layer["name"], field=file.gpkg_id, row=i, previous=seen[key_text]
                    ),
                )
            if key_text != str(value):
                trimmed_rows.add(i)
            seen[key_text] = i
            shape, inside = _geometry(blob, layer, i)
            if not inside:
                mismatches.append(i)
            geometries.append(shape)
        if not seen:
            raise Problem(zh.GPKG_NO_PARCELS)
        notes = [zh.GPKG_USED.format(name=file.name, layer=layer["name"], field=file.gpkg_id)]
        if trimmed_rows:
            notes.append(zh.ID_STRIPPED.format(name=file.name, count=len(trimmed_rows)))
        alerts = []
        if mismatches:
            alerts.append(zh.GPKG_STALE_HEADER.format(count=len(mismatches), row=mismatches[0]))
        extent = layer["extent"]
        if extent is not None and not _contains(extent, tuple(sh.total_bounds(geometries))):
            alerts.append(zh.GPKG_STALE_LAYER)
        warning = zh.GPKG_MEASURED.format(reason="，".join(alerts)) if alerts else ""
        origin = PackageSource(layer["name"], file.gpkg_id, primary, trimmed_rows)
        return layer["epsg"], list(seen), geometries, notes, warning, origin
