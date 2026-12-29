"""Read supported ZIP members in memory and retain a trace to their original container."""

import base64
import hashlib
import io
import stat
import unicodedata
import zlib
from collections.abc import Callable
from pathlib import PurePosixPath
from zipfile import ZIP_DEFLATED, ZIP_STORED, BadZipFile, LargeZipFile, ZipFile, ZipInfo

from sa_spec import zh
from sa_spec.models import MAX_FILES, ArchiveRef, File, Issue, Json, Reply, UnpackQuery

from sa_data.bands import MAX_BLOCK
from sa_data.encoded import binary
from sa_data.shp import SUFFIXES

# Reuse the in-memory TIFF block budget for the entire expanded batch.
BUDGET = MAX_BLOCK
RASTERS = {".tif", ".tiff"}
TEXT = {".geojson", ".json"}
SUPPORTED = SUFFIXES | TEXT | RASTERS | {".csv", ".gpkg"}


def check_member(member: ZipInfo) -> PurePosixPath:
    name = member.orig_filename
    parts = name.removesuffix("/").split("/")
    if (
        name != member.filename
        or not name.isprintable()
        or len(name) > 255
        or "\\" in name
        or ":" in name
        or any(not p or p.endswith((" ", ".")) for p in parts)
        or member.flag_bits & 1
        or (not name.isascii() and not member.flag_bits & 0x800)
        or member.compress_type not in {ZIP_STORED, ZIP_DEFLATED}
        or stat.S_IFMT(member.external_attr >> 16)
        not in {0, stat.S_IFDIR if member.is_dir() else stat.S_IFREG}
    ):
        raise Issue("zip_member")
    path = PurePosixPath(name)
    if member.is_dir():
        if member.file_size:
            raise Issue("zip_member")
    elif path.suffix.lower() not in SUPPORTED or member.file_size <= 0:
        raise Issue("zip_member")
    return path


def members(item: File, remaining: int, limit: int) -> tuple[list[File], int]:
    if len(item.content) > 4 * ((BUDGET + 2) // 3):
        raise Issue("zip_limit")
    raw = binary(item.content)
    if len(raw) > BUDGET:
        raise Issue("zip_limit")
    digest = hashlib.sha256(raw).hexdigest()
    files: list[File] = []
    with ZipFile(io.BytesIO(raw)) as source:
        for entry in source.infolist():
            path = check_member(entry)
            if entry.is_dir():
                continue
            if len(files) >= limit or entry.file_size > remaining:
                raise Issue("zip_limit")
            data = source.read(entry)
            if len(data) != entry.file_size:
                raise Issue("zip_invalid")
            remaining -= len(data)
            suffix = path.suffix.lower()
            files.append(
                File(
                    name=path.name,
                    content=data.decode("utf-8") if suffix in TEXT else base64.b64encode(data).decode(),
                    codec=item.codec if suffix in {".shp", ".csv"} else None,
                    source_epsg=item.source_epsg if suffix == ".csv" else None,
                    xy_order=item.xy_order if suffix == ".csv" else None,
                    archive=ArchiveRef(name=item.name, member=str(path), sha256=digest),
                )
            )
    if not files:
        raise Issue("zip_member")
    return files, remaining


def unordered(files: list[File]) -> bool:
    rasters = [f for f in files if PurePosixPath(f.name.lower()).suffix in RASTERS]
    return len(rasters) > 1 and any(f.archive for f in rasters)


def check_groups(files: list[File]) -> None:
    names = set()
    groups: dict[str, tuple[str, str]] = {}
    for item in files:
        key = unicodedata.normalize("NFC", item.name).casefold()
        if key in names:
            raise Issue("duplicate_file")
        names.add(key)
        path = PurePosixPath(key)
        if path.suffix in SUFFIXES:
            ref = item.archive
            folder = (ref.sha256, str(PurePosixPath(ref.member).parent)) if ref else ("", "")
            if groups.setdefault(path.stem, folder) != folder:
                raise Issue("zip_group")


def unpack(query: UnpackQuery, files: list[File], step: Callable[[int], None]) -> Reply:
    step(0)
    expanded: list[File] = []
    remaining = BUDGET
    notices = []
    if len(files) > MAX_FILES or any(f.archive for f in files):
        raise Issue("zip_limit")
    for item in files:
        if not item.name.lower().endswith(".zip"):
            expanded.append(item)
            continue
        try:
            extracted, remaining = members(item, remaining, MAX_FILES - len(expanded))
        except Issue:
            raise
        except (
            BadZipFile,
            LargeZipFile,
            ValueError,
            OSError,
            EOFError,
            zlib.error,
            RuntimeError,
        ) as exc:
            raise Issue("zip_invalid") from exc
        expanded.extend(extracted)
        notices.append(zh.ZIP_IMPORT.format(name=item.name, count=len(extracted)))
    if not notices:
        raise Issue("zip_invalid")
    if len(expanded) > MAX_FILES:
        raise Issue("zip_limit")
    step(1)
    check_groups(expanded)
    if unordered(expanded):
        if not query.summary_only:
            raise Issue("zip_order")
        notices.append(zh.ZIP_UNORDERED)
    step(2)
    result: Json = {"files": [file.model_dump(exclude_none=True) for file in expanded]}
    return Reply(outcome="unchanged", result=result, notices=notices)
