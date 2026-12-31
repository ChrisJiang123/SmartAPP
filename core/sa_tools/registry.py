from __future__ import annotations

import base64
import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from pydantic import ValidationError
from sa_spec import zh
from sa_spec.models import (
    MAX_FILES,
    BandQuery,
    BufferGuideQuery,
    BufferQuery,
    ChangeQuery,
    CustomQuery,
    DetailedIssue,
    File,
    GeographicQuery,
    GpkgQuery,
    HelmertQuery,
    Issue,
    Json,
    LineageQuery,
    NdviQuery,
    PairInspection,
    ParcelLookup,
    PointLookup,
    ProjectionQuery,
    Query,
    Reply,
    Strict,
    StripAdvice,
    SurveyQuery,
    UnpackQuery,
    UtmQuery,
    VectorCheckQuery,
    VersionQuery,
    WebQuery,
    ZonalQuery,
    bind_files,
)

from sa_tools.description import OUTPUTS, parameters, workload
from sa_tools.handlers import (
    audit,
    buffer,
    buffer_projection,
    catalog,
    change,
    clear,
    custom,
    expire,
    inspect,
    inspect_bands,
    inspect_pair,
    ndvi,
    nearby,
    parcel_check,
    project,
    recommend,
    review,
    suggest,
    suggest_utm,
    summarize,
    survey,
    unpack,
)
from sa_tools.parcel_lookup import parcels
from sa_tools.point_lookup import points

if TYPE_CHECKING:
    from sa_tools.project import ProjectRef


@dataclass(frozen=True)
class Command[T: Strict]:
    name: str
    description: str
    handler: Callable[[T, list[File], Callable[[int], None]], Reply] | None
    model: type[T]
    modifies: bool = True
    inputs: tuple[str, ...] = ("parcel", "water")
    counts: tuple[int, ...] = (2,)
    project_handler: Callable[[T, ProjectRef, Callable[[int], None]], Reply] | None = None


def _buffer_replay(request: Json, files: list[File]) -> Reply:
    replay = execute("gis.buffer", request, files)
    if replay.error in ("crs", "web_extent", "prefix") and len(replay.notices) == 1:
        # A stricter coordinate check may reject a layer from an earlier version.
        # Preserve the integrity failure and show which input needs review.
        raise DetailedIssue("integrity", zh.BUFFER_RECHECK_CRS + replay.notices[0])
    if replay.error or "geopackage" not in replay.result:
        raise Issue("integrity")
    return replay


def buffer_archive(query: VersionQuery, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    from sa_data.formats import needs_escape
    from sa_data.result_archive import buffer_package, canonical
    from sa_spec.provenance import rounded_radius

    step(0)
    n, record, files = project.checked_version(query.version)
    if record.get("analysis") != "buffer":
        raise Issue("buffer_only")
    if project.buffer_draft is not None:
        draft = project.buffer_draft
        if query.version is not None or draft.get("analysis") != "buffer":
            raise Issue("buffer_only")
        original, changed = record["query"], draft["query"]
        fields = {
            key for key in original.keys() | changed.keys() if original.get(key) != changed.get(key)
        }
        if len(fields) > 1 or fields - {"radius", "area_unit"}:
            raise Issue("integrity")
        record = dict(draft)
        if "geopackage" in record:
            raw_layer = base64.b64decode(record.pop("geopackage"), validate=True)
            record["gpkgId"] = hashlib.sha256(raw_layer).hexdigest()
    step(1)
    q = record["query"]
    extra = bool(q.get("export_uncovered"))
    with_layer = extra or bool(q.get("export_coverage"))
    request = q if with_layer else {**q, "export_coverage": True}
    replay = _buffer_replay(request, files)
    # Before the source-order ledger, buffer rows were sorted like a proximity
    # query. Validate that exact order for existing projects, without rewriting them.
    expected_rows = replay.result["rows"]
    if "rowOrder" not in record:
        expected_rows = sorted(expected_rows, key=lambda row: (row["distance"], row["id"]))
    elif record["rowOrder"] != "source":
        raise Issue("integrity")
    if canonical(record.get("rows")) != canonical(expected_rows):
        raise Issue("integrity")
    for field in (
        "area",
        "covered",
        "remaining",
        "zoneArea",
        "outside",
        "crs",
        "count",
        "parcels",
        "water",
        "zone",
    ):
        if canonical(record.get(field)) != canonical(replay.result[field]):
            raise Issue("integrity")
    layer = base64.b64decode(replay.result["geopackage"], validate=True)
    if with_layer and hashlib.sha256(layer).hexdigest() != record.get("gpkgId"):
        raise Issue("integrity")
    missing = None
    if extra:
        missing = layer
        positive = _buffer_replay({**q, "export_uncovered": False, "export_coverage": True}, files)
        for field in ("parcels", "covered", "count", "crs"):
            if canonical(record[field]) != canonical(positive.result[field]):
                raise Issue("integrity")
        layer = base64.b64decode(positive.result["geopackage"], validate=True)
    step(2)
    example = record.get("siteExample") is True
    if example and (not replay.result.get("siteExample") or record.get("demo") is not True):
        raise Issue("integrity")
    parcel_example = record.get("parcelExample") is True
    if parcel_example and (not replay.result.get("parcelExample") or record.get("demo") is not True):
        raise Issue("integrity")
    binary, losses = buffer_package(
        record["rows"], layer, missing, site_example=example, parcel_example=parcel_example
    )
    notices = [zh.CSV_ID_ESCAPE] if any(needs_escape(r["id"]) for r in record["rows"]) else []
    if project.buffer_draft is None and rounded_radius(record.get("origins", {})):
        notices.append(zh.OLD_RADIUS)
    return Reply(
        notices=notices,
        losses=losses,
        outcome="unchanged",
        result={
            "version": n if project.buffer_draft is None else None,
            "parcels": len(record["rows"]),
            "uncovered": extra,
            "sha256": hashlib.sha256(binary).hexdigest(),
            "archive": base64.b64encode(binary).decode("ascii"),
        },
    )


def ndvi_archive(query: VersionQuery, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    from sa_data.result_archive import canonical, ndvi_package

    step(0)
    n, record, files = project.checked_version(query.version)
    if record.get("analysis") != "ndvi":
        raise Issue("ndvi_only")
    step(1)
    replay = execute("rs.ndvi", record["query"], files)
    if replay.error or not replay.result or "geotiff" not in replay.result:
        raise Issue("integrity")
    for field in (
        "query",
        "stats",
        "width",
        "height",
        "crs",
        "count",
        "pixelArea",
        "extent",
        "calibration",
    ):
        if canonical(record.get(field)) != canonical(replay.result[field]):
            raise Issue("integrity")
    for field in ("validity", "pixelReport"):
        if field in record and canonical(record[field]) != canonical(replay.result[field]):
            raise Issue("integrity")
    if canonical(record.get("labelledBands")) != canonical(replay.result.get("labelledBands")):
        raise Issue("integrity")
    layer = base64.b64decode(replay.result.pop("geotiff"), validate=True)
    if hashlib.sha256(layer).hexdigest() != record["rasterId"]:
        raise Issue("integrity")
    step(2)
    if "sampleScenes" in record:
        if record["sampleScenes"] != replay.result.get("sampleScenes") or record.get("demo") is not True:
            raise Issue("integrity")
    else:
        # Recreate earlier packages with their original file list.
        replay.result.pop("sampleScenes", None)
    binary = ndvi_package(replay.result, layer)
    return Reply(
        outcome="unchanged",
        result={
            "version": n,
            "pixels": record["count"],
            "sha256": hashlib.sha256(binary).hexdigest(),
            "archive": base64.b64encode(binary).decode("ascii"),
        },
    )


def survey_archive(query: VersionQuery, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    from sa_data.formats import needs_escape
    from sa_data.result_archive import canonical, restore_lengths, survey_package
    from sa_data.survey import SavedPairTable

    step(0)
    n, record, files = project.checked_version(query.version)
    if record.get("analysis") != "survey" or "variant" in record["query"]:
        raise Issue("plane_only")
    step(1)
    if "roleFormat" in record and record["roleFormat"] != "exact":
        raise Issue("integrity")
    replay = execute("survey.fit", record["query"], files)
    # Earlier projects accepted padded roles. Only replay the original file of
    # a saved version. Neither new input nor the public query can select this rule.
    padded = "roleFormat" not in record and replay.error == "survey_rows"
    if padded:
        stored: list[File] = [SavedPairTable.model_validate(f.model_dump()) for f in files]
        replay = execute("survey.fit", record["query"], stored)
    if replay.error or not replay.result:
        raise Issue("integrity")
    if "residualFormat" in record and record["residualFormat"] != replay.result["residualFormat"]:
        raise Issue("integrity")
    if isinstance(record.get("stats"), dict) and "maxCheckHorizontal" not in record["stats"]:
        restore_lengths(replay.result)
    elif "residualFormat" not in record:
        restore_lengths(replay.result, vector=True)
    for field in ("analysis", "query", "crs", "rows", "fit", "count", "hull"):
        if canonical(record.get(field)) != canonical(replay.result[field]):
            raise Issue("integrity")
    # Older projects have a subset of the check summaries.
    stats = record.get("stats")
    if (
        not isinstance(stats, dict)
        or not {"controls", "checks", "checkRmse", "checkHeight"} <= stats.keys()
        or any(
            key not in replay.result["stats"]
            or canonical(value) != canonical(replay.result["stats"][key])
            for key, value in stats.items()
        )
    ):
        raise Issue("integrity")
    step(2)
    sample = replay.result["demo"]
    notices = [zh.SURVEY_EXAMPLE] if sample else []
    if padded:
        notices.append(zh.SAVED_PAIR_ROLES)
    if "exampleChecked" in record:
        if record["exampleChecked"] is not True or record.get("demo") is not sample:
            raise Issue("integrity")
    else:
        # Preserve bytes and download receipts for versions preceding the example marker.
        replay.result["demo"] = False
    if "inputColumns" in record:
        if canonical(record["inputColumns"]) != canonical(replay.result["inputColumns"]):
            raise Issue("integrity")
        notices.append(zh.PAIR_COLUMNS.format(**replay.result["inputColumns"]))
    else:
        # Earlier transform.json downloads predate the exact source/reference column mapping.
        replay.result.pop("inputColumns")
    if any(needs_escape(r["id"]) for r in replay.result["rows"] if r["role"] == "check"):
        notices.append(zh.CSV_ID_ESCAPE)
    binary = survey_package(replay.result)
    return Reply(
        notices=notices,
        outcome="unchanged",
        result={
            "version": n,
            "checks": stats["checks"],
            "sha256": hashlib.sha256(binary).hexdigest(),
            "archive": base64.b64encode(binary).decode("ascii"),
        },
    )


def lineage(query: LineageQuery, project: ProjectRef, step: Callable[[int], None]) -> Reply:
    if query.branches:
        from sa_tools.audit import audit as inspect_history

        return inspect_history(Strict(), project, step, with_branches=True)
    step(0)
    step(1)
    chain = project.trace(query.version)
    step(2)
    return Reply(outcome="unchanged", result={"lineage": chain})


COMMANDS: dict[str, Command[Any]] = {
    "gis.buffer_archive": Command(
        zh.BUFFER_ZIP_TITLE,
        zh.BUFFER_ZIP_DESCRIPTION,
        None,
        VersionQuery,
        False,
        ("project",),
        (0,),
        buffer_archive,
    ),
    "gis.buffer_projection": Command(
        "缓冲投影建议",
        "对两层经纬度范围和缓冲半径核对共同投影带，不修改数据。",
        buffer_projection,
        BufferGuideQuery,
        False,
    ),
    "survey.helmert": Command(
        "三维公共点拟合",
        "用显式投影、椭球高和约定模型拟合地心七参数或三平移一尺度，独立检核并检查平面与地心三维外推。",
        survey,
        HelmertQuery,
        True,
        ("survey_table",),
        (1,),
    ),
    "survey.archive": Command(
        zh.BUNDLE_TITLE,
        zh.BUNDLE_DESCRIPTION,
        None,
        VersionQuery,
        False,
        ("project",),
        (0,),
        survey_archive,
    ),
    "survey.fit": Command(
        "平面四参数",
        "仅按控制点拟合平面相似变换与高程平移，使用独立检查点检核。",
        survey,
        SurveyQuery,
        True,
        ("survey_table",),
        (1,),
    ),
    "rs.zonal": Command(
        "按地块统计变化",
        "比较同网格两期影像，按像元中心归属汇总地块变化。支持 GeoJSON 和同名 SHP 文件组。",
        change,
        ZonalQuery,
        True,
        ("before", "after", "parcels"),
        (3,),
    ),
    "rs.check_pair": Command(
        zh.PAIR_INSPECT_TITLE,
        zh.PAIR_INSPECT_DESCRIPTION,
        inspect_pair,
        PairInspection,
        False,
        ("before", "after"),
        (2, 3),
    ),
    "rs.change": Command(
        "两期影像变化",
        "按输入顺序比较相同网格上的波段，按绝对差阈值统计变化。",
        change,
        ChangeQuery,
        True,
        ("before", "after"),
        (2,),
    ),
    "rs.ndvi_archive": Command(
        zh.NDVI_ZIP_TITLE,
        zh.NDVI_ZIP_DESCRIPTION,
        None,
        VersionQuery,
        False,
        ("project",),
        (0,),
        ndvi_archive,
    ),
    "rs.ndvi": Command(
        "植被指数",
        "计算单景 GeoTIFF 的 NDVI，保留原网格和空值。",
        ndvi,
        NdviQuery,
        True,
        ("raster",),
        (1,),
    ),
    "rs.bands": Command(
        "影像波段识别",
        "识别红光和近红外对应的实际层号，缺少依据时提供像元统计。",
        inspect_bands,
        BandQuery,
        False,
        ("raster",),
        (1,),
    ),
    "project.expire": Command(
        "按保留期清理",
        "启动时按用户设置的保留天数清理过期对话，保留仍在使用的数据。",
        None,
        Strict,
        True,
        ("project",),
        (0,),
        expire,
    ),
    "project.records": Command(
        "核对本机记录",
        "统计当前项目的对话、版本和导入批次。",
        None,
        Strict,
        False,
        ("project",),
        (0,),
        review,
    ),
    "project.clear": Command(
        "清除本机记录",
        "仅在本机设置中核对并授权后，清除当前项目的对话和各版数据。",
        None,
        Strict,
        True,
        ("project",),
        (0,),
        clear,
    ),
    "project.audit": Command(
        zh.AUDIT_NAME, zh.AUDIT_DESCRIPTION, None, Strict, False, ("project",), (0,), audit
    ),
    "project.parcels": Command(
        zh.PARCELS_TITLE, zh.PARCELS_DESCRIPTION, None, ParcelLookup, False, ("project",), (0,), parcels
    ),
    "project.points": Command(
        zh.POINTS_TITLE, zh.POINTS_DESCRIPTION, None, PointLookup, False, ("project",), (0,), points
    ),
    "project.lineage": Command(
        "成果来源",
        "核对项目输入，按版本追溯操作、参数和来源。",
        None,
        LineageQuery,
        False,
        ("project",),
        (0,),
        lineage,
    ),
    "data.unpack": Command(
        "读取压缩包",
        "在内存中检查 ZIP 内的数据文件，保留成员路径与压缩包摘要。",
        unpack,
        UnpackQuery,
        False,
        ("zip", "file"),
        tuple(range(1, MAX_FILES + 1)),
    ),
    "data.parcel_check": Command(
        zh.PARCEL_CHECK_NAME,
        zh.PARCEL_CHECK_DESCRIPTION,
        parcel_check,
        VectorCheckQuery,
        False,
        ("parcel",),
        (1,),
    ),
    "data.gpkg_catalog": Command(
        "地块图层目录",
        "只读核对 GeoPackage 图层登记、坐标系与候选编号字段。不会查询要素行。",
        catalog,
        GpkgQuery,
        False,
        ("gpkg",),
        (1,),
    ),
    "data.summary": Command(
        "附件摘要",
        "只读识别图层、影像网格和测量点表，列出坐标范围与待核对信息。",
        summarize,
        Strict,
        False,
        ("file",),
        tuple(range(1, MAX_FILES + 1)),
    ),
    "data.check": Command(
        "数据检查",
        "检查图层坐标、字段、几何、同名点分布或单景 TIFF 网格与像元。",
        inspect,
        VectorCheckQuery,
        False,
        ("vector", "raster"),
        (1, 2),
    ),
    "crs.geographic": Command(
        "经纬度反算",
        "将 CGCS2000 点坐标转换为经度、纬度。",
        project,
        GeographicQuery,
        True,
        ("points",),
        (1,),
    ),
    "crs.recommend": Command(
        zh.ADVICE_NAME, zh.ADVICE_DESCRIPTION, recommend, Strict, False, ("points",), (1,)
    ),
    "crs.suggest": Command(
        zh.STRIP_ADVICE_TITLE,
        zh.STRIP_ADVICE_DESCRIPTION,
        suggest,
        StripAdvice,
        False,
        ("points",),
        (1,),
    ),
    "crs.utm_suggest": Command(
        "UTM 分带建议",
        "按全部点位的经纬度核对 WGS 84 UTM 带号和半球。",
        suggest_utm,
        Strict,
        False,
        ("points",),
        (1,),
    ),
    "crs.utm": Command(
        "UTM 点坐标转换",
        "在 WGS 84 经纬度与 UTM 分带之间变换二维点。",
        project,
        UtmQuery,
        True,
        ("points",),
        (1,),
    ),
    "crs.web": Command(
        "网页点坐标转换",
        "在 WGS 84 经纬度与 Web 墨卡托之间变换二维点。",
        project,
        WebQuery,
        True,
        ("points",),
        (1,),
    ),
    "crs.custom": Command(
        zh.CUSTOM_TITLE, zh.CUSTOM_DESCRIPTION, custom, CustomQuery, True, ("points",), (1,)
    ),
    "crs.project": Command(
        "坐标转换",
        zh.STRIP_DESCRIPTION,
        project,
        ProjectionQuery,
        True,
        ("points",),
        (1,),
    ),
    "gis.near": Command("周边地块", zh.NEAR_DESCRIPTION, nearby, Query),
    "gis.buffer": Command(
        "缓冲区分析", "合并水源缓冲区，按地块切分覆盖和剩余面积。", buffer, BufferQuery
    ),
}


def describe(command: str) -> Json:
    item = COMMANDS[command]
    schema = item.model.model_json_schema()
    defaults = parameters(command, schema)
    outputs = OUTPUTS.get(
        command, ("map", "table") if item.modifies and not item.project_handler else ("report",)
    )
    return {
        "id": command,
        "name": item.name,
        "description": item.description,
        "schema": schema,
        "inputs": list(item.inputs),
        "inputCounts": list(item.counts),
        "outputs": list(outputs),
        "modifies": item.modifies,
        "deterministic": command != "project.expire",
        "resources": workload(command, item.project_handler is not None),
        "defaults": defaults,
    }


def sample_files() -> list[File]:
    from sa_data.sample import example

    return example()


def validate(command: str, params: Json) -> Strict:
    if command not in COMMANDS:
        raise Issue("command")
    try:
        model: type[Strict] = COMMANDS[command].model
        return model.model_validate(params)
    except ValidationError as exc:
        errors = exc.errors(include_input=False)
        for error in errors:
            if error["loc"] == ("radius",):
                reason = error.get("ctx", {}).get("error")
                if isinstance(reason, DetailedIssue):
                    raise DetailedIssue("params", reason.notice) from exc
        if command in ("rs.ndvi", "rs.bands", "rs.change", "rs.zonal", "rs.check_pair"):
            fields = {error["loc"] for error in errors if error["type"] != "extra_forbidden"}
            band = bool(fields & {("band",), ("red_band",), ("nir_band",)})
            if ("threshold",) in fields:
                if band:
                    raise DetailedIssue("params", zh.PAIR_NUMBERS) from exc
                for error in errors:
                    if error["loc"] == ("threshold",):
                        reason = error.get("ctx", {}).get("error")
                        if isinstance(reason, DetailedIssue):
                            raise DetailedIssue("params", reason.notice) from exc
                raise DetailedIssue("params", zh.PAIR_LIMIT) from exc
            if band:
                raise DetailedIssue("params", zh.BAND_INTEGER) from exc
        raise Issue("params") from exc


def execute(
    command: str,
    params: Json,
    files: list[File],
    step: Callable[[int], None] = lambda _: None,
    *,
    workspace: ProjectRef | None = None,
) -> Reply:
    from sa_crs.plane import extent_scope

    with extent_scope():
        return _execute(command, params, files, step, workspace)


def _execute(
    command: str,
    params: Json,
    files: list[File],
    step: Callable[[int], None],
    workspace: ProjectRef | None,
) -> Reply:
    from sa_data.archive import unordered
    from sa_data.csv_points import CsvChoice, RowErrors, convert, decode_table
    from sa_data.encoded import check_batch
    from sa_data.geopackage import GpkgChoice
    from sa_data.inspect import inspect_raster
    from sa_data.pair_check import inspect_pairs, pair_header
    from sa_data.shp import EncodingChoice, normalize

    try:
        query = validate(command, params)
        item_spec = COMMANDS[command]
        if item_spec.project_handler:
            if files or workspace is None:
                raise Issue("project_scope")
            return item_spec.project_handler(query, workspace, step)
        if item_spec.handler is None or workspace is not None:
            raise Issue("project_scope")
        site_job = command in {
            "gis.near",
            "gis.buffer",
            "gis.buffer_projection",
            "data.check",
            "data.summary",
        }
        if any(
            (f.site_key or f.site_east or f.site_north)
            and (not site_job or not f.name.lower().endswith(".csv") or f.xy_order)
            for f in files
        ):
            raise Issue("site_column")
        files = bind_files(files)
        check_batch(files)
        if command == "data.unpack":
            return item_spec.handler(query, files, step)
        if command != "data.summary" and unordered(files):
            raise Issue("zip_order")
        if any(f.name.lower().endswith(".zip") for f in files):
            batch = execute("data.unpack", {"summary_only": command == "data.summary"}, files)
            if batch.error:
                return batch
            members = [File.model_validate(item) for item in batch.result["files"]]
            reply = execute(command, params, members, step)
            reply.notices.extend(batch.notices)
            return reply
        if command in {
            "data.summary",
            "data.gpkg_catalog",
            "rs.bands",
            "rs.ndvi",
            "rs.check_pair",
            "rs.change",
            "rs.zonal",
            "survey.fit",
            "survey.helmert",
        }:
            return item_spec.handler(query, files, step)
        if isinstance(query, VectorCheckQuery) and query.source:
            if any(f.name.lower().endswith((".tif", ".tiff")) for f in files):
                raise Issue("check_vector_only")
            for file in files:
                if file.source_epsg is not None and file.source_epsg != query.source:
                    raise DetailedIssue(
                        "source_conflict",
                        zh.LAYER_SOURCE_CONFLICT.format(
                            name=file.name, actual=file.source_epsg, source=query.source
                        ),
                    )
        if any(f.name.lower().endswith((".tif", ".tiff")) for f in files):
            if command == "data.check":
                return inspect_raster(files, step)
            raise Issue("raster")
        decoded = None
        if command == "data.check" and len(files) == 1 and files[0].name.lower().endswith(".csv"):
            decoded = decode_table(files[0])
            if pair_header(decoded[1]):
                if isinstance(query, VectorCheckQuery) and query.source:
                    raise Issue("check_vector_only")
                if files[0].site_key or files[0].site_east or files[0].site_north:
                    raise Issue("site_column")
                return inspect_pairs(files[0], decoded, step)
        shape_readings: list[Json] = []
        inputs, notes = normalize(files, readings=shape_readings)
        if command == "data.parcel_check":
            checked = item_spec.handler(query, inputs, step)
            checked.notices.extend(notes)
            return checked
        tables = [i.name.casefold() for i in inputs if i.name.lower().endswith(".csv")]
        if len(set(tables)) != len(tables):
            raise Issue("duplicate_file")
        readings: list[Json] = []
        digests: list[Json] = []
        for index, item in enumerate(inputs):
            if item.name.lower().endswith(".csv"):
                if (
                    isinstance(query, (BufferQuery, BufferGuideQuery, VectorCheckQuery))
                    and query.source
                    and item.source_epsg is None
                ):
                    item = item.model_copy(update={"source_epsg": query.source})
                inputs[index], notice = convert(
                    item, decoded, allow_site=site_job, readings=readings, digests=digests
                )
                notes.append(notice)
        reply = item_spec.handler(query, inputs, step)
        if readings and reply.result and not reply.error:
            reply.result["pointReadings"] = readings
            reply.result["pointDigests"] = digests
        if shape_readings and reply.result and not reply.error and item_spec.modifies:
            if command in {"gis.near", "gis.buffer"}:
                from sa_data.parcels import record_attachments

                record_attachments(files, inputs, reply.result)
            reply.result["shapeReadings"] = shape_readings
        reply.notices.extend(notes)
        return reply
    except DetailedIssue as exc:
        return Reply(error=str(exc), notices=[exc.notice])
    except RowErrors as exc:
        return Reply(
            error="survey_rows" if command in ("survey.fit", "survey.helmert") else "csv_rows",
            notices=exc.notices,
        )
    except GpkgChoice as exc:
        return Reply(error="gpkg_choice", choice=exc.choice)
    except CsvChoice as exc:
        return Reply(
            error={
                "source_epsg": "csv_source",
                "height_datum": "survey_height",
                **dict.fromkeys(zh.SITE_COLUMNS, "site_column"),
            }.get(exc.choice["kind"], "csv_axes"),
            choice=exc.choice,
        )
    except EncodingChoice as exc:
        return Reply(error="encoding", choice={"name": exc.name, "options": exc.choices})
    except ValidationError:
        return Reply(error="params")
    except Issue as exc:
        return Reply(error=str(exc))
    except (OverflowError, ArithmeticError, ValueError):
        return Reply(error="geometry")
