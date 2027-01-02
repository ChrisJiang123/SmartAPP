import re
import secrets
import threading
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal

from sa_spec import area as areas
from sa_spec import zh
from sa_spec.models import (
    BUFFER_MAX,
    BUFFER_MIN,
    BufferQuery,
    ChangeQuery,
    CustomQuery,
    DetailedIssue,
    File,
    GeographicQuery,
    HelmertQuery,
    Issue,
    Json,
    NdviQuery,
    ProjectionQuery,
    Query,
    Reply,
    SurveyQuery,
    UtmQuery,
    WebQuery,
    ZonalQuery,
    bind_files,
    is_utm,
)
from sa_spec.provenance import resolved_params, rounded_radius, rounded_threshold, verify_origins
from sa_tools.project import (
    ChatPosition,
    ChatReadError,
    ChatWriteError,
    Project,
    ProjectRef,
    record_identity,
)
from sa_tools.registry import execute, sample_files

from sa_agent.gis_origins import gis_origins
from sa_agent.intent import Intent, direction_options, lineage_request, parse, summary_request
from sa_agent.origins import complete_origins
from sa_agent.projection_origins import projection_origins, projection_proof
from sa_agent.radius_request import excluded as excluded_radius
from sa_agent.radius_request import labels as radius_labels
from sa_agent.raster_origins import band_origins, request_origins
from sa_agent.spatial_request import missing as missing_spatial
from sa_agent.survey_basis import question as basis_question
from sa_agent.survey_origins import survey_origins
from sa_agent.survey_request import reenter_projection, survey_request, uncertain_basis
from sa_agent.vegetation import refusal as vegetation_refusal


def converted_area_text(value: float) -> str:
    """Render the existing display precision without rounding to six decimal places again."""
    return format(Decimal(str(value)), ",f").removesuffix(".0")


def area_text(area: float) -> str:
    if 0 < area < 1e-6:
        return f"{area:.6g}"
    return f"{area:,.6f}".rstrip("0").rstrip(".")


class NeedsInput(Exception):
    def __init__(self, choice: Json):
        self.choice = choice


def resolve_input(last: Json, answer: str, inputs: list[File]) -> list[File]:
    kind = last.get("choiceKind", "codec")
    if kind not in {
        "source_epsg",
        "xy_order",
        "codec",
        "height_datum",
        "gpkg_layer",
        "gpkg_id",
        *zh.SITE_COLUMNS,
    }:
        raise Issue("integrity")
    options = last["options"]
    keys: list[str] = last.get("choiceValues") or last.get("codecs") or []
    raw = unicodedata.normalize("NFKC", answer).strip()
    supplied = last.get("surveyParams")
    if supplied is not None and kind in ("source_epsg", "height_datum"):
        follow = survey_request(raw, reference_reply=True)
        if follow is not None:
            if uncertain_basis(raw)[1]:
                raise Issue("survey_references")
            if len(inputs) != 1 or inputs[0].name != last["pickFile"]:
                raise Issue("files")
            f = inputs[0]
            updates: Json = {}
            for name, attr in (("epsg", "source_epsg"), ("datum", "height_datum")):
                if name in follow:
                    known = supplied.get(name) or getattr(f, attr)
                    if known and known != follow[name]:
                        raise Issue("survey_references")
                    updates[attr] = follow[name]
            if kind not in updates:
                raise Issue("survey_references")
            return [File.model_validate(f.model_dump() | updates)]
    if answer.strip() in options:
        raw = keys[options.index(answer.strip())]
    if kind in ("gpkg_layer", "gpkg_id", *zh.SITE_COLUMNS):
        selected = raw if answer.strip() in options else answer.strip()
        if selected not in keys or sum(f.name == last["pickFile"] for f in inputs) != 1:
            raise Issue("site_column" if kind in zh.SITE_COLUMNS else "gpkg_choice")
        picks = {kind: selected}
        if kind == "gpkg_id":
            picks["gpkg_layer"] = last["pickLayer"]
        return [
            File.model_validate(f.model_dump() | picks) if f.name == last["pickFile"] else f
            for f in inputs
        ]
    value: str | int
    if kind == "source_epsg":
        match = re.fullmatch(r"(?:epsg\s*[:：]?\s*)?([0-9]{4,5})", raw, re.IGNORECASE)
        if not match or int(match[1]) < 1000:
            raise Issue("csv_source")
        value = int(match[1])
    else:
        value = raw.upper() if kind == "xy_order" else raw.lower()
        if kind == "height_datum":
            value = "1985 国家高程基准" if raw.replace(" ", "") == "1985国家高程基准" else raw
            if value not in keys:
                raise Issue("survey_height")
        if value not in keys:
            raise Issue("csv_axes" if kind == "xy_order" else "encoding")
    if sum(f.name == last["pickFile"] for f in inputs) != 1:
        raise Issue("files")
    return [
        File.model_validate(f.model_dump() | {kind: value}) if f.name == last["pickFile"] else f
        for f in inputs
    ]


class Cancelled(Exception):
    pass


@dataclass
class Job:
    text: str
    files: list[File]
    words: list[str]
    expected: ChatPosition
    receipt: str | None = None
    steps: list[str] = field(default_factory=list)
    total: int = 0
    stopped: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)
    plan: Intent | None = None
    interrupted: list[str] = field(default_factory=list)

    def message(self) -> Json:
        message: Json = {"user": "\n".join(self.words)}
        if self.interrupted:
            message["interrupted"] = self.interrupted.copy()
        return message


class Service:
    def __init__(self, db: Project) -> None:
        self.db = db
        self.jobs: dict[str, Job] = {}
        self._completed: dict[str, tuple[int, str]] = {}
        self._unsaved: dict[str, tuple[str, str | None]] = {}
        self.lock = threading.RLock()
        self._review: tuple[str, str, tuple[int, int]] | None = None
        self.planner: Callable[[str, Json | None, bool], Intent] = parse

    def records(self, ticket: str | None = None) -> Json:
        with self.lock:
            prior, self._review = self._review, None
            if self.jobs:
                raise Issue("records_busy")
            revision = None
            if ticket is not None:
                if not prior or not secrets.compare_digest(ticket.encode(), prior[0].encode()):
                    raise Issue("denied")
                revision = prior[1]
                identity = prior[2]
                if record_identity(self.db.path) != identity:
                    raise Issue("records_changed")
            else:
                identity = record_identity(self.db.path)
            reply = execute(
                "project.clear" if revision else "project.records",
                {},
                [],
                workspace=ProjectRef(
                    self.db.path, "", confirmed_revision=revision, reviewed_file=identity
                ),
            )
            if reply.error:
                raise Issue(reply.error)
            result = reply.result
            if revision is not None:
                self._completed.clear()
                self._unsaved.clear()
            if revision is None:
                token = secrets.token_hex(32)
                self._review = (token, result.pop("revision"), identity)
                result["ticket"] = token
            return result

    def wait_for_turn(self, key: str, *, follow_up: bool = False) -> None:
        # The optional follow-up uses one ordinary desktop polling interval.
        # Never wait under the save lock or follow a replacement job's event.
        with self.lock:
            job = self.jobs.get(key)
        if job is not None:
            job.finished.wait(0.130 if follow_up else 0.032)

    def state(self, key: str, *, strict_result: bool = False) -> Json:
        with self.lock:
            job = self.jobs.get(key)
            result = self.db.read(key, strict_result=strict_result)
            if failure := self._unsaved.get(key):
                reason, receipt = failure
                result["warning"] = zh.ERRORS[reason]
                if receipt:
                    result["unsavedReceipt"] = receipt
            result["busy"] = (
                {"words": list(job.words), "steps": list(job.steps), "total": job.total} if job else None
            )
            return result

    def stop(self, key: str) -> None:
        with self.lock:
            job = self.jobs.pop(key, None)
            if job:
                job.stopped.set()
                job.finished.set()
                self._save(key, job, job.message() | {"answer": zh.ERRORS["stopped"]}, {})

    def submit(
        self,
        key: str,
        text: str,
        files: list[File],
        *,
        seen: int | None = None,
        after: str | None = None,
        strict_result: bool = False,
    ) -> tuple[str, int] | None:
        with self.lock:
            state = self.db.read(key, strict_result=strict_result, for_turn=True)
            # A queued correction refers to a request that could still have
            # failed after its HTTP acknowledgement. Never apply it to the old map.
            failed = self._unsaved.get(key)
            if after is not None and failed and failed[1] == after:
                return None
            # Only a receipt for this exact save can bridge one unseen turn.
            turns = len(state["entries"])
            if (
                seen is not None
                and turns != seen
                and (after is None or turns != seen + 1 or self._completed.get(key) != (seen, after))
            ):
                self._unsaved[key] = ("chat_changed", None)
                return None
            self._completed.pop(key, None)
            prior = self.jobs.get(key)
            self._unsaved.pop(key, None)
            job = Job(text, bind_files(files), [text], ChatPosition.from_state(state))
            if prior:
                prior.stopped.set()
                prior.finished.set()
                if prior.expected != job.expected:
                    self.jobs.pop(key, None)
                    self._unsaved[key] = ("chat_changed", None)
                    return None
                # A new batch starts its own request, even when the previous save is still pending.
                if files:
                    job.interrupted = [*prior.interrupted, *prior.words]
                else:
                    job.interrupted = prior.interrupted.copy()
                    job.words = [*prior.words, text]
                    job.files = bind_files(prior.files)
                    job.text = "，".join(job.words)
            if seen is not None:
                job.receipt = secrets.token_hex(16)
            self.jobs[key] = job
            threading.Thread(target=self._run, args=(key, job, state), daemon=True).start()
            # The next read could already include a save from another window.
            return (job.receipt, turns) if job.receipt else None

    def _run(self, key: str, job: Job, state: Json) -> None:
        def step(i: int) -> None:
            with self.lock:
                if job.stopped.is_set():
                    raise Cancelled
                steps = (
                    zh.SURVEY_STEPS
                    if job.plan and job.plan.action == "survey"
                    else zh.PAIR_COUNT_STEPS
                    if job.plan
                    and job.plan.action in ("ask_change", "inspect_pair")
                    and "band" not in job.plan.query
                    else zh.PAIR_INSPECT_STEPS
                    if job.plan and job.plan.action in ("inspect_pair", "ask_change", "ask_zonal")
                    else zh.CHANGE_STEPS
                    if job.plan and job.plan.action == "change"
                    else zh.NDVI_STEPS
                    if job.plan and job.plan.action == "ndvi"
                    else zh.PARCEL_STEPS
                    if job.plan and job.plan.action == "parcel_check"
                    else zh.GPKG_STEPS
                    if job.plan and job.plan.action == "catalog"
                    else zh.SUMMARY_STEPS
                    if job.plan and job.plan.action == "summary"
                    else zh.INSPECT_STEPS
                    if job.plan and job.plan.action == "check"
                    else zh.RASTER_STEPS
                    if job.plan and job.plan.action == "raster_check"
                    else zh.BAND_STEPS
                    if job.plan and job.plan.action == "bands"
                    else zh.PARCELS_STEPS
                    if job.plan and job.plan.action == "parcel_lookup"
                    else zh.POINTS_STEPS
                    if job.plan and job.plan.action == "point_lookup"
                    else zh.AUDIT_STEPS
                    if job.plan and job.plan.action == "audit"
                    else zh.BUFFER_ZIP_STEPS
                    if job.plan and job.plan.query.get("bufferBundle")
                    else zh.NDVI_ZIP_STEPS
                    if job.plan and job.plan.query.get("ndviBundle")
                    else zh.BUNDLE_STEPS
                    if job.plan and job.plan.query.get("surveyBundle")
                    else zh.LINEAGE_STEPS
                    if job.plan and job.plan.action == "lineage"
                    else zh.ADVICE_STEPS
                    if job.plan and job.plan.action == "recommend"
                    else zh.PROJECT_STEPS
                    if job.plan
                    and job.plan.action
                    in ("project", "geographic", "web", "utm", "ask_utm", "ask_meridian", "custom")
                    else zh.STEPS
                )
                job.total = len(steps)
                if not job.steps or job.steps[-1] != steps[i]:
                    job.steps.append(steps[i])

        entry = job.message()
        entry["files"] = [f.name for f in job.files]
        opts: Json = {}

        def command(name: str, params: Json, inputs: list[File]) -> Reply:
            if name in (
                "project.lineage",
                "project.parcels",
                "project.points",
                "project.audit",
                "survey.archive",
                "rs.ndvi_archive",
                "gis.buffer_archive",
            ):
                reply = execute(name, params, inputs, step, workspace=ProjectRef(self.db.path, key))
            else:
                reply = execute(name, params, inputs, step)
            if reply.choice:
                raise NeedsInput(reply.choice)
            if reply.error:
                if (
                    name == "project.parcels"
                    and reply.error == "version_missing"
                    and not params.get("version")
                ):
                    raise Issue("parcel_result")
                if (
                    name == "project.points"
                    and reply.error == "version_missing"
                    and not params.get("version")
                ):
                    raise Issue("point_result")
                if (
                    name in ("rs.change", "rs.zonal")
                    and reply.error == "pair_calibration"
                    and len(reply.notices) == 1
                ):
                    raise DetailedIssue(reply.error, reply.notices[0] + zh.CALIBRATION_RETRY)
                if len(reply.notices) == 1 and (
                    reply.error
                    in (
                        "field_repeat",
                        "crs",
                        "web_extent",
                        "source_conflict",
                        "csv_encoding",
                        "raster",
                        "calibration",
                    )
                    or (reply.error == "params" and reply.notices[0] == zh.BAND_INTEGER)
                    or (name == "gis.buffer_archive" and reply.error == "integrity")
                ):
                    raise DetailedIssue(reply.error, reply.notices[0])
                if reply.notices:
                    entry["problems"] = reply.notices
                if reply.error == "grid" and name in ("rs.check_pair", "rs.change", "rs.zonal"):
                    raise DetailedIssue("grid", zh.PAIR_LOCATION_CHECK)
                raise Issue(reply.error)
            return reply

        current = state["current"]
        last = state["entries"][-1] if state["entries"] else {}
        origins: Json = {}
        retrying = False
        uncertain: set[str] = set()
        try:
            unavailable = bool(current and current.get("unavailable"))
            if unavailable:
                # A validated rollback is the only operation allowed to depend
                # on an unreadable head. Never pass its values to the planner.
                if job.files or len(job.words) != 1:
                    raise Issue("integrity")
                try:
                    action = parse(job.text, None, False).action
                except Issue as exc:
                    raise Issue("integrity") from exc
                if action != "undo":
                    raise Issue("integrity")
            if any(f.name.lower().endswith(".zip") for f in job.files):
                unpack_params = {"summary_only": True} if summary_request(job.words[0]) else {}
                batch = execute("data.unpack", unpack_params, job.files)
                if batch.error:
                    raise Issue(batch.error)
                job.files = [File.model_validate(item) for item in batch.result["files"]]
                entry["archiveNote"] = " ".join(batch.notices)
            previous = current["query"] if current and not unavailable and not state["pending"] else None
            words = job.words
            retrying = bool(
                not unavailable
                and state["pending"]
                and not job.files
                and last.get("retry")
                and job.text not in {"撤回", "撤销", "重做"}
                and not lineage_request(job.text)
            )
            if retrying:
                inputs, _ = self.db.files(state["pending"])
                job.files = resolve_input(last, job.text, inputs)
                words = last["retry"]
            if not job.files and last.get("checkedBand") and "阈值" in job.text:
                previous = {"checkedBand": last["checkedBand"]}
            if not job.files and state["pending"] and last.get("pendingSite"):
                previous = {"site_label": last["pendingSite"]}
            if not job.files and last.get("askMeridian"):
                previous = {
                    "needMeridian": True,
                    "prefix": last.get("prefix", False),
                    "width": last.get("stripWidth"),
                }
            if not job.files and state["pending"] and last.get("bufferRequest"):
                previous = {"bufferRequest": last["bufferRequest"]}
            if not job.files and state["pending"] and last.get("pairPending"):
                previous = {
                    "pairPending": last["pairPending"],
                    "validityPending": last.get("validityPending", False),
                }
            if not job.files and state["pending"] and last.get("zonalPending"):
                previous = {"zonalPending": last["zonalPending"]}
            if not job.files and state["pending"] and last.get("parcelInspection"):
                previous = {"parcelInspection": last["parcelInspection"]}
            if not job.files and state["pending"] and last.get("spatialPending"):
                previous = {"spatialPending": last["spatialPending"]}
            if (
                not job.files
                and state["pending"]
                and last.get("checkedVector")
                and "epsg" in unicodedata.normalize("NFKC", job.text).lower()
            ):
                previous = {"checkedVector": last["checkedVector"]}
            replacement = None
            if len(words) == 1 and len(job.files) == 1 and job.files[0].name.lower().endswith(".csv"):
                replacement = reenter_projection(words[0])
            if retrying and last.get("gisRetry"):
                retry = last["gisRetry"]
                if retry["action"] not in ("query", "buffer", "change", "ask_grid", "inspect_pair"):
                    raise Issue("integrity")
                plan = Intent(retry["action"], retry["query"], defaulted=retry["defaulted"])
            elif retrying and "variant" in last.get("surveyParams", {}):
                plan = Intent("survey", last["surveyParams"])
            else:
                plan = self.planner(replacement or words[0], previous, bool(job.files))
            for extra in [] if retrying and last.get("gisRetry") else words[1:]:
                context = (
                    {"pairPending": plan.query, "validityPending": plan.validity}
                    if plan.action == "ask_change"
                    else {"zonalPending": plan.query}
                    if plan.action == "ask_zonal"
                    else {"checkedVector": {"action": plan.action, "query": plan.query}}
                    if plan.action in ("check", "parcel_check") and plan.query.get("source")
                    else plan.query or previous
                )
                updated = self.planner(extra, context, False)
                if plan.buffer_zip and updated.action != "buffer":
                    raise Issue("scope")
                plan = Intent(
                    updated.action,
                    updated.query,
                    plan.example or updated.example,
                    updated.defaulted,
                    updated.options,
                    plan.buffer_zip or updated.buffer_zip,
                    updated.validity,
                    updated.clarify_parcel,
                )
            resume_buffer = (
                last.get("pendingBuffer")
                if state["pending"]
                else current and current.get("analysis") == "buffer"
            )
            if (
                plan.action == "query"
                and (not job.files or retrying)
                and not plan.example
                and resume_buffer
            ):
                plan = Intent(
                    "buffer",
                    plan.query
                    | {
                        "title": plan.query["title"]
                        if previous and "radius" in previous
                        else plan.query.get("site_label", "") + zh.GRID_TITLE
                    },
                    plan.example,
                    plan.defaulted,
                )
            if (
                plan.action == "bands"
                and ("red_band" in plan.query or "nir_band" in plan.query)
                and not job.files
                and (
                    (state["pending"] and last.get("needNdvi")) or (previous and "red_band" in previous)
                )
            ):
                plan = Intent("ndvi", plan.query)
            if plan.action == "ask_zonal" and not plan.clarify_parcel:
                attached = job.files
                if not attached and state["pending"]:
                    attached, _ = self.db.files(state["pending"])
                if any(f.name.lower().endswith((".shp", ".gpkg")) for f in attached):
                    plan = Intent("change", plan.query | {"source": None})
            if unavailable and plan.action != "undo":
                raise Issue("integrity")
            job.plan = plan
            ask_precise_limit = False
            ask_precise_radius = False
            if plan.action == "buffer" and not BUFFER_MIN <= plan.query["radius"] <= BUFFER_MAX:
                raise Issue("radius_range")
            if plan.action in ("ask_grid", "query", "buffer"):
                prior = (
                    last.get("pendingOrigins", {})
                    if state["pending"] and (not job.files or retrying)
                    else current.get("origins", {})
                    if current
                    and current.get("analysis") in ("near", "buffer")
                    and not job.files
                    and not plan.example
                    else {}
                )
                if not prior and not plan.example and (not job.files or retrying):
                    legacy = (
                        last.get("bufferRequest", plan.query if retrying else {})
                        if state["pending"]
                        else previous or {}
                    )
                    if "radius" in legacy or last.get("bufferRequest"):
                        prior = {
                            k: {"source": "unknown", "reason": zh.ORIGIN_LEGACY, "value": v}
                            for k, v in legacy.items()
                            if v is not None
                        }
                origins = gis_origins(
                    plan.query,
                    [] if retrying else job.words,
                    prior,
                    [*state["entries"], entry],
                    defaulted=plan.defaulted,
                )
                if rounded_radius(origins):
                    if state["pending"] and last.get("bufferRequest") and not job.files:
                        # Preserve the projection the user just supplied. Only the
                        # original distance must be replaced before calculation.
                        pending_grid = dict(plan.query)
                        del pending_grid["radius"]
                        del origins["radius"]
                        plan = Intent("ask_grid", pending_grid)
                        job.plan = plan
                        ask_precise_radius = True
                    else:
                        raise DetailedIssue("params", zh.RECHECK_RADIUS)
            if plan.action in ("ask_change", "ask_zonal", "change") or (
                plan.action == "rename"
                and current
                and current.get("analysis") in ("change", "ndvi", "survey")
            ):
                prior = (
                    last.get("pendingOrigins", {})
                    if state["pending"] and (not job.files or retrying)
                    else current.get("origins", {})
                    if current and not job.files
                    else {}
                )
                if state["pending"] and not prior and (retrying or last.get("zonalPending")):
                    # Projects saved before per-parameter records cannot prove a prior quote.
                    old = plan.query if retrying else last["zonalPending"]
                    prior = {
                        k: {"source": "unknown", "reason": zh.ORIGIN_LEGACY, "value": v}
                        for k, v in old.items()
                        if v is not None
                    }
                if plan.action == "change" and last.get("checkedBand") and not job.files:
                    prior = last["pendingOrigins"]
                origins = request_origins(
                    plan.query,
                    job.words if not retrying else [],
                    len(state["entries"]) + 1,
                    prior,
                    plan.action == "rename",
                )
                verify_origins(origins, {k: plan.query[k] for k in origins}, [*state["entries"], entry])
                if plan.action in ("change", "ask_zonal") and rounded_threshold(origins):
                    # This can occur while finishing a question saved by an old
                    # version. Keep the newly supplied layer or parcel source.
                    query = dict(plan.query)
                    del query["threshold"]
                    del origins["threshold"]
                    if plan.action == "ask_zonal":
                        query["needParcelSource"] = True
                    plan = Intent("ask_change", query, validity=plan.validity)
                    job.plan = plan
                    ask_precise_limit = True
            if plan.action in (
                "ask_meridian",
                "custom",
                "project",
                "geographic",
                "web",
                "utm",
                "ask_utm",
                "recommend",
            ):
                origins = projection_origins(
                    {} if plan.action == "ask_utm" else plan.query,
                    job.words,
                    last,
                    current if not state["pending"] else None,
                    [*state["entries"], entry],
                    job.files,
                    retrying=retrying,
                )
            layer_counts = ""
            if plan.action in ("ask_change", "ask_zonal"):
                # Only ask for the next parameter if both images have the requested band.
                attached = job.files
                if not attached and state["pending"]:
                    attached, _ = self.db.files(state["pending"])
                zonal = (
                    plan.action == "ask_zonal"
                    or "source" in plan.query
                    or plan.query.get("needParcelSource")
                )
                if zonal:
                    images = [f for f in attached if f.name.lower().endswith((".tif", ".tiff"))]
                    if len(images) == len(attached):
                        raise Issue("zonal_input")
                else:
                    images = attached
                if "band" in plan.query:
                    checked_pair = command("rs.check_pair", {"band": plan.query["band"]}, images)
                else:
                    if len(images) != 2 or not all(
                        f.name.lower().endswith((".tif", ".tiff")) for f in images
                    ):
                        raise Issue("zonal_input" if zonal else "pair")
                    checked_pair = command("rs.check_pair", {"grid_only": True}, images)
                    before, after = checked_pair.result["counts"]
                    layer_counts = zh.PAIR_COUNTS.format(before=before, after=after)
                entry.update(steps=job.steps, notices=checked_pair.notices)
            if plan.action == "ask_helmert":
                if not job.files and not state["pending"]:
                    raise Issue("survey_header")
                origins = survey_origins(
                    plan.query, job.files, last, [*state["entries"], entry], retrying=False
                )
                entry.update(
                    answer=missing_spatial(plan.query), spatialPending=plan.query, pendingOrigins=origins
                )
                opts.update(files=job.files, pending=True)
            elif plan.action == "ask_change":
                if not job.files and not state["pending"]:
                    raise Issue("pair")
                question = (
                    zh.PAIR_ASK_BOTH
                    if plan.query.get("needPairValues")
                    else zh.PAIR_ASK_THRESHOLD.format(**plan.query)
                    if "band" in plan.query
                    else zh.PAIR_ASK_BAND.format(**plan.query)
                )
                if ask_precise_limit:
                    question = zh.RECHECK_THRESHOLD
                entry.update(
                    answer=layer_counts + question, pairPending=plan.query, pendingOrigins=origins
                )
                if plan.validity:
                    entry["validityPending"] = True
                opts.update(files=job.files, pending=True)
            elif plan.action == "ask_zonal":
                if not job.files and not state["pending"]:
                    raise Issue("zonal_input")
                question = zh.ZONAL_ROLE if plan.clarify_parcel else zh.ZONAL_SOURCE
                entry.update(answer=question, zonalPending=plan.query, pendingOrigins=origins)
                opts.update(files=job.files, pending=True)
            elif plan.action == "inspect_pair":
                images = job.files
                if not images:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("pair")
                    images, _ = self.db.files(dataset)
                if "source" in plan.query and all(
                    f.name.lower().endswith((".tif", ".tiff")) for f in images
                ):
                    raise Issue("zonal_input")
                explicit: Json = {
                    k: plan.query[k] for k in ("band", "source") if plan.query.get(k) is not None
                }
                resuming = not job.files and state["pending"] and last.get("parcelInspection")
                origins = request_origins(
                    explicit,
                    [] if retrying else job.words,
                    len(state["entries"]) + 1,
                    last.get("pendingOrigins", {}) if retrying or resuming else {},
                    False,
                )
                verify_origins(origins, explicit, [*state["entries"], entry])
                try:
                    report = command("rs.check_pair", plan.query, images)
                except Issue as exc:
                    if str(exc) in {"zonal_source", "source_conflict"}:
                        entry.update(
                            parcelInspection={k: v for k, v in plan.query.items() if k != "source"},
                            pendingOrigins={k: v for k, v in origins.items() if k == "band"},
                        )
                        opts.update(files=images if not state["pending"] else job.files, pending=True)
                    raise
                entry.update(answer=report.result["summary"], steps=job.steps, notices=report.notices)
                pending = bool(job.files or state["pending"])
                inspection_files = job.files
                if "parcelCount" in report.result:
                    # Let the actual calculation read PRJ or GeoPackage metadata again.
                    follow: Json = {"source": plan.query.get("source")}
                    if "band" in explicit:
                        follow["band"] = explicit["band"]
                    else:
                        follow["needPairValues"] = True
                    entry.update(pairPending=follow, pendingOrigins=origins)
                    if not pending:
                        inspection_files = images
                        pending = True
                elif "band" in plan.query:
                    entry.update(checkedBand=plan.query["band"], pendingOrigins=origins)
                elif pending:
                    if not job.files and (last.get("pairPending") or last.get("checkedBand")):
                        for saved_key in (
                            "pairPending",
                            "checkedBand",
                            "pendingOrigins",
                            "validityPending",
                        ):
                            if saved_key in last:
                                entry[saved_key] = last[saved_key]
                    else:
                        entry.update(pairPending={"needPairValues": True}, pendingOrigins={})
                opts.update(files=inspection_files, pending=pending)
            elif plan.action == "change":
                scenes = job.files
                if not scenes:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("pair")
                    scenes, _ = self.db.files(dataset)
                route = "rs.zonal" if "source" in plan.query else "rs.change"
                report = command(route, plan.query, scenes)
                out = report.result
                out["origins"] = complete_origins(
                    out, plan.query, origins, current, [*state["entries"], entry]
                )
                out.update(notices=report.notices, losses=report.losses, demo=bool(out.get("demo")))
                whole = area_text(out["stats"]["area"])
                answer = zh.CHANGE_SUMMARY.format(area_text=whole, **out["stats"])
                change_details = report.notices + report.losses
                if "zonal" in out:
                    zones = out["zonal"]
                    inside = zones["inside"]
                    # Whole-grid changes cannot stand in for missing observations in a parcel.
                    answer = (
                        zh.ZONAL_NO_VALID
                        if inside["area"] is None
                        else zh.ZONAL_CHANGE.format(area_text=area_text(inside["area"]), **inside)
                    )
                    missing = {r["status"] for r in zones["rows"] if r["status"] != "observed"}
                    answer += zh.zonal_all(whole, zones["unobserved"], missing)
                    change_details.append(zh.ZONAL_SUMMARY.format(**zones))
                elif plan.validity:
                    counts = {r["class"]: r["pixels"] for r in out["validity"]["rows"]}
                    answer = zh.PAIR_VALIDITY_SUMMARY.format(
                        area_text=whole, total=out["validity"]["total"], **counts
                    )
                entry.update(answer=answer, steps=job.steps, notices=change_details)
                if out.get("sampleScenes"):
                    warning = (
                        zh.ZONAL_EXAMPLE_SHORT if out.get("parcelExample") else zh.SCENE_EXAMPLE_SHORT
                    )
                    entry["answer"] = warning + entry["answer"]
                elif out.get("parcelExample"):
                    entry["answer"] = zh.PARCEL_EXAMPLE_SHORT + entry["answer"]
                opts.update(files=job.files, output=out, command=route)
            elif plan.action == "ndvi":
                images = job.files
                if not images:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("raster")
                    images, _ = self.db.files(dataset)
                params = plan.query
                if not job.files and state["pending"] and last.get("needNdvi"):
                    params = last.get("pendingBands", {}) | params
                previous_bands = last.get("bands")
                if (
                    not job.files
                    and not params
                    and state["pending"]
                    and previous_bands
                    and previous_bands.get("origin") == "user"
                    and not previous_bands["namedPair"]
                ):
                    params = previous_bands["selected"]
                origins = band_origins(
                    params,
                    job.words,
                    last.get("pendingOrigins", {}) if not job.files and state["pending"] else {},
                    [*state["entries"], entry],
                )
                report = command("rs.ndvi", params, images)
                if report.outcome == "unchanged":
                    details = report.result["bands"]
                    prompt = zh.BAND_ASK if details["canChoose"] else zh.BAND_REVIEW
                    answer = prompt.format(reason=details["reason"])
                    if details["canChoose"]:
                        if "red_band" in params:
                            answer = zh.ASK_NIR.format(**params)
                        elif "nir_band" in params:
                            answer = zh.ASK_RED.format(**params)
                    entry.update(
                        answer=answer,
                        pendingBands=params,
                        pendingOrigins=origins,
                        bands=details,
                        needNdvi=details["canChoose"],
                        notices=report.notices,
                        steps=job.steps,
                    )
                    opts.update(files=job.files, pending=True)
                else:
                    out = report.result
                    out["origins"] = complete_origins(
                        out, params, origins, current, [*state["entries"], entry]
                    )
                    out.update(notices=report.notices, losses=report.losses, demo=bool(out.get("demo")))
                    stats = out["stats"]
                    answer = (
                        zh.NDVI_SUMMARY if stats["total"] != stats["valid"] else zh.NDVI_COMPLETE
                    ).format(
                        valid=stats["valid"], mean=stats["mean"], invalid=stats["total"] - stats["valid"]
                    )
                    if out.get("sampleScenes"):
                        answer = zh.SCENE_EXAMPLE_SHORT + answer
                    if out.get("labelledBands"):
                        answer += zh.NDVI_REVIEWED_SHORT
                    elif len(report.notices) > 1:
                        answer += zh.NDVI_REVIEW
                    step(3)
                    entry.update(answer=answer, steps=job.steps, notices=report.notices + report.losses)
                    opts.update(files=job.files, output=out, command="rs.ndvi")
            elif plan.action == "bands":
                job.plan = Intent("bands", plan.query)
                images = job.files
                if not images and state["pending"]:
                    images, _ = self.db.files(state["pending"])
                report = command("rs.bands", plan.query, images)
                details = report.result
                answer = (
                    (zh.BAND_CODES if details["namedPair"] else zh.BAND_RESULT).format(
                        **details["selected"], origin=zh.BAND_ORIGINS[details["origin"]]
                    )
                    if details["selected"]
                    else (zh.BAND_ASK if details["canChoose"] else zh.BAND_REVIEW).format(
                        reason=details["reason"]
                    )
                )
                if "calibration" in details.get("issues", []):
                    answer += zh.ERRORS["calibration"]
                entry.update(answer=answer, bands=details, steps=job.steps, notices=report.notices)
                if details["origin"] == "user":
                    entry["pendingOrigins"] = band_origins(
                        plan.query, job.words, {}, [*state["entries"], entry]
                    )
                opts.update(files=job.files, pending=True)
            elif plan.action in ("lineage", "audit", "point_lookup", "parcel_lookup"):
                if last.get("checkedBand") and not job.files:
                    entry.update(checkedBand=last["checkedBand"], pendingOrigins=last["pendingOrigins"])
                if state["pending"]:
                    opts["pending"] = True
                    for field_name in (
                        "retry",
                        "gisRetry",
                        "pickLayer",
                        "options",
                        "pickFile",
                        "choiceKind",
                        "choiceValues",
                        "codecs",
                        "askMeridian",
                        "stripWidth",
                        "askUtm",
                        "prefix",
                        "pendingBuffer",
                        "pendingSite",
                        "surveyParams",
                        "needNdvi",
                        "pendingBands",
                        "bufferRequest",
                        "radiusOptions",
                        "radiusLabels",
                        "optionLabels",
                        "spatialPending",
                        "pairPending",
                        "validityPending",
                        "zonalPending",
                        "parcelInspection",
                        "checkedVector",
                        "pendingOrigins",
                    ):
                        if field_name in last:
                            entry[field_name] = last[field_name]
                if plan.action == "parcel_lookup":
                    detail_reply = command("project.parcels", plan.query, job.files)
                    lookup = detail_reply.result
                    if lookup["analysis"] == "change" and "identifierSource" not in lookup:
                        detail = lookup["zone"]
                        status = detail["status"]
                        if "zoneCount" in lookup:
                            message = zh.zone_count(status, valid=detail["valid"], **lookup["zoneCount"])
                        elif "zoneMetric" in lookup:
                            message = zh.zone_rate(status, **lookup["zoneMetric"])
                        elif status == "observed":
                            message = zh.ZONE_CHANGE.format(**detail)
                        else:
                            message = zh.ZONE_STATUS[status]
                        answer = zh.PARCEL_CHANGE.format(
                            version=lookup["version"], id=lookup["id"], detail=message
                        )
                        if detail.get("extent") == "partial":
                            answer += zh.ZONE_PARTIAL
                        if (
                            not lookup["mapped"]
                            and status != "outside_grid"
                            and detail.get("extent") != "partial"
                        ):
                            answer += zh.ZONE_TABLE_ONLY
                    elif "identifierSource" in lookup:
                        origin = lookup["identifierSource"]
                        template = zh.PARCEL_ID_GENERATED if origin["generated"] else zh.PARCEL_ID_FIELD
                        if "layer" in origin:
                            template = zh.PARCEL_ID_PACKAGE
                        elif "attributes" in origin:
                            template = zh.PARCEL_ID_SHP
                        elif lookup["analysis"] == "change":
                            template = zh.PARCEL_ID_ZONE
                        answer = template.format(version=lookup["version"], id=lookup["id"], **origin)
                    elif "coveragePercent" in lookup:
                        percent = lookup["coveragePercent"]
                        partial = 0 < percent < 100
                        label = float(f"{percent:.6g}")
                        if partial and label == 100:
                            label = percent
                        template = zh.PARCEL_PARTIAL_RATE if partial else zh.PARCEL_RATE
                        answer = template.format(
                            version=lookup["version"], id=lookup["id"], value=converted_area_text(label)
                        )
                    elif "displayValue" in lookup:
                        value = lookup["displayValue"]
                        template = zh.PARCEL_CONVERTED if value else zh.PARCEL_ZERO
                        answer = template.format(
                            version=lookup["version"],
                            id=lookup["id"],
                            field=zh.PARCEL_AREA_NAMES[lookup["measurement"]],
                            value=converted_area_text(value),
                            unit=lookup["displayUnit"],
                        )
                    else:
                        row = lookup.get("row")
                        if row and lookup.get("measurement"):
                            template = (
                                zh.PARCEL_TO_SITE
                                if lookup.get("site_label")
                                else zh.PARCEL_MEASUREMENTS[lookup["measurement"]]
                            )
                        elif lookup["analysis"] == "buffer":
                            template = zh.PARCEL_COVERAGE if row else zh.PARCEL_EXCLUDED
                        else:
                            template = zh.PARCEL_HIT if row else zh.PARCEL_MISS
                        fields = row or {"id": lookup["id"]}
                        if row and lookup.get("measurement") == "distance":
                            # Match the map's whole-metre labels without rounding fractional distances.
                            fields = {**row, "distance": str(row["distance"]).removesuffix(".0")}
                        answer = template.format(
                            version=lookup["version"],
                            site_label=lookup.get("site_label"),
                            **fields,
                        )
                    if lookup.get("row") and (measured_from := lookup.get("referenceFile")):
                        answer += zh.MEASURE_FILE.format(
                            feature=lookup["referenceFeature"], **measured_from
                        )
                    entry.update(
                        answer=answer + "".join(detail_reply.notices),
                        parcelLookup=lookup,
                        steps=job.steps,
                        notices=detail_reply.notices,
                    )
                elif plan.action == "point_lookup":
                    lookup = command("project.points", plan.query, job.files).result
                    if plan.query.get("peak") and lookup.get("peak"):
                        answer = zh.survey_peak(version=lookup["version"], **lookup["peak"])
                    elif residual := lookup.get("residual"):
                        answer = zh.point_residual(lookup["version"], lookup["point"]["id"], **residual)
                    elif point := lookup.get("point"):
                        basis = zh.POINT_LOCAL if lookup["crs"] is None else f"EPSG:{lookup['crs']}"
                        if coordinate := lookup.get("coordinate"):
                            answer = zh.point_coordinate(
                                lookup["version"],
                                point["id"],
                                basis,
                                lookup["analysis"] == "survey",
                                coordinate["axis"],
                                coordinate["value"],
                            )
                        else:
                            template = (
                                zh.POINT_DEGREES if lookup["unit"] == "degree" else zh.POINT_POSITION
                            )
                            answer = template.format(version=lookup["version"], basis=basis, **point)
                    else:
                        answer = zh.POINT_COUNT.format(**lookup)
                    entry.update(answer=answer, pointLookup=lookup, steps=job.steps, notices=[])
                elif plan.action == "audit":
                    checked = command("project.audit", {}, job.files).result
                    answer = zh.AUDIT_SUMMARY.format(**checked)
                    if checked["rasters"] or checked["vectors"]:
                        answer += zh.AUDIT_EXPORTS.format(**checked)
                    if "archiveReferences" in checked:
                        answer = answer.removesuffix("。") + zh.AUDIT_PACKAGES.format(
                            total=checked["archiveReferences"]
                        )
                    details = []
                    if warnings := checked.get("rasterReview"):
                        details.append(answer)
                        summary = zh.AUDIT_IMAGE_SUMMARY if checked["rasters"] else zh.AUDIT_SUMMARY
                        answer = zh.AUDIT_IMAGE_REVIEW + summary.format(**checked)
                        entry["problems"] = [
                            zh.AUDIT_IMAGE_DETAIL.format(
                                version=warning["version"],
                                source=zh.AUDIT_IMAGE_SOURCES[warning["source"]],
                                reason=zh.AUDIT_IMAGE_REASONS[warning["reason"]].format(
                                    band=warning.get("band"),
                                    row=warning.get("row"),
                                    column=warning.get("column"),
                                ),
                            )
                            for warning in warnings
                        ]
                    if distances := checked.get("radiusReview"):
                        if checked.get("rasterReview"):
                            answer = zh.AUDIT_MIXED_REVIEW + zh.AUDIT_IMAGE_SUMMARY.format(**checked)
                        else:
                            details.append(answer)
                            answer = zh.AUDIT_RADIUS_REVIEW + zh.AUDIT_SUMMARY.format(**checked)
                        entry.setdefault("problems", []).extend(
                            zh.AUDIT_RADIUS_DETAIL.format(version=number) for number in distances
                        )
                    if pacific := checked.get("pacificReview"):
                        review_images = bool(checked.get("rasterReview"))
                        review_radii = bool(checked.get("radiusReview"))
                        if review_images or review_radii:
                            other = zh.AUDIT_PACIFIC_OTHERS[review_images, review_radii]
                            answer = zh.AUDIT_PACIFIC_MIXED.format(other=other)
                        else:
                            details.append(answer)
                            answer = zh.AUDIT_PACIFIC_REVIEW
                        answer += zh.AUDIT_SUMMARY.format(**checked)
                        entry.setdefault("problems", []).extend(
                            zh.AUDIT_PACIFIC_DETAIL.format(version=number) for number in pacific
                        )
                    if checked["legacy"]:
                        answer += zh.AUDIT_LEGACY.format(**checked)
                    entry.update(answer=answer, audit=checked, steps=job.steps, notices=details)
                elif plan.query.get("bufferBundle"):
                    split_reply = command(
                        "gis.buffer_archive", {"version": plan.query["version"]}, job.files
                    )
                    split_files = split_reply.result
                    entry["notices"] = split_reply.notices + split_reply.losses
                    split_files.pop("archive")
                    template = (
                        zh.BUFFER_ZIP_REVIEW
                        if zh.OLD_RADIUS in split_reply.notices
                        else zh.BUFFER_ZIP_READY
                    )
                    if split_reply.losses:
                        template = (
                            zh.OLD_RADIUS if zh.OLD_RADIUS in split_reply.notices else ""
                        ) + zh.BUFFER_ZIP_ROUNDED
                    message = template.format(
                        layers=zh.ZIP_BOTH if split_files["uncovered"] else zh.ZIP_COVERAGE,
                        **split_files,
                    )
                    entry.update(answer=message + "".join(split_reply.losses), bufferBundle=split_files)
                elif plan.query.get("ndviBundle"):
                    ndvi_files = command(
                        "rs.ndvi_archive", {"version": plan.query["version"]}, job.files
                    ).result
                    ndvi_files.pop("archive")
                    entry.update(answer=zh.NDVI_ZIP_READY.format(**ndvi_files), ndviBundle=ndvi_files)
                elif plan.query.get("surveyBundle"):
                    bundle_reply = command(
                        "survey.archive", {"version": plan.query["version"]}, job.files
                    )
                    bundle = bundle_reply.result
                    entry["notices"] = bundle_reply.notices
                    bundle.pop("archive")
                    entry.update(answer=zh.BUNDLE_READY.format(**bundle), surveyBundle=bundle)
                elif plan.query.get("branches"):
                    branch_report = command("project.lineage", plan.query, job.files).result
                    nodes = branch_report["branches"]
                    entry.update(
                        answer=zh.BRANCH_SUMMARY.format(total=len(nodes)) if nodes else zh.BRANCH_EMPTY,
                        branches=nodes,
                        branchParams=branch_report["branchParams"],
                    )
                else:
                    report = command("project.lineage", plan.query, job.files)
                    history = report.result["lineage"]
                    distinct = {
                        (source["name"], source["sha256"])
                        for row in history
                        for source in row["sources"]
                    }
                    entry.update(
                        answer=zh.LINEAGE.format(
                            number=history[-1]["version"], count=len(history), files=len(distinct)
                        ),
                        lineage=history,
                    )
            elif plan.action == "undo":
                if not current:
                    raise Issue("undo")
                entry["answer"] = (
                    zh.RESTORED.format(version=current["parent"]) if current["parent"] else zh.RESET
                )
                opts["undo"] = True
            elif plan.action == "redo":
                entry["answer"] = zh.RESTORED.format(version=self.db.redo_target(key))
                opts["redo"] = True
            elif plan.action == "recommend":
                inputs = job.files
                if not inputs:
                    dataset = state["pending"] or (current and current["dataset"])
                    if dataset:
                        inputs, _ = self.db.files(dataset)
                if not inputs:
                    entry.update(answer=zh.ADVICE_INPUT)
                else:
                    report = command("crs.recommend", {}, inputs)
                    info = report.result
                    entry.update(answer=info["reason"], notices=report.notices, steps=job.steps)
                    entry["pendingOrigins"] = origins
                    if info["geographic"] == 4490:
                        entry.update(askMeridian=True, prefix=False)
                    else:
                        entry["askUtm"] = True
                    if info["options"]:
                        entry["options"] = [zh.ADVICE_OPTION.format(code=c) for c in info["options"]]
                    opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action == "ask_crs":
                if not job.files and not state["pending"] and not current:
                    raise Issue("missing")
                entry.update(answer=zh.ASK_CRS, options=zh.CRS_CHOICES)
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action == "ask_utm":
                inputs = job.files
                if not inputs:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("missing")
                    inputs, _ = self.db.files(dataset)
                report = command("crs.utm_suggest", {}, inputs)
                candidate = report.result["candidate"]
                answer = zh.UTM_MISSING
                options = [zh.UTM_INVERSE]
                if candidate:
                    if "zone" in plan.query and plan.query["zone"] != candidate["epsg"] % 100:
                        answer = zh.UTM_CONFLICT
                    else:
                        answer = zh.UTM_ASK.format(**candidate)
                        options.insert(0, zh.UTM_OPTION.format(code=candidate["epsg"]))
                entry.update(answer=answer, options=options, askUtm=True, pendingOrigins=origins)
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action == "ask_meridian":
                inputs = job.files
                if not inputs:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("missing")
                    inputs, _ = self.db.files(dataset)
                report = command("crs.suggest", {"width": plan.query.get("width", 3)}, inputs)
                cm = report.result["meridian"]
                options = [zh.CRS_CHOICES[0]]
                answer = zh.ASK_BAND_EDGE
                if plan.query.get("width") == 6:
                    entry["stripWidth"] = 6
                    answer = zh.ASK_SIX_EDGE
                    if cm is not None:
                        answer = zh.ASK_SIX_CANDIDATE.format(meridian=cm, zone=(cm + 3) // 6)
                        options.insert(0, zh.BAND_OPTION.format(meridian=cm))
                elif cm is not None:
                    answer = zh.ASK_MERIDIAN.format(meridian=cm, zone=cm // 3)
                    options.insert(0, zh.BAND_OPTION.format(meridian=cm))
                entry.update(
                    answer=answer,
                    options=options,
                    askMeridian=True,
                    prefix=plan.query["prefix"],
                    pendingOrigins=origins,
                )
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action == "catalog":
                inputs = job.files
                if not inputs:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("missing")
                    inputs, _ = self.db.files(dataset)
                report = command("data.gpkg_catalog", plan.query, inputs)
                entry.update(answer=report.result["summary"], notices=report.notices, steps=job.steps)
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action == "summary":
                inputs = job.files
                if not inputs:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("missing")
                    inputs, _ = self.db.files(dataset)
                if plan.query.get("archiveOnly") and any(not item.archive for item in inputs):
                    raise Issue("zip_scope")
                report = command("data.summary", {}, inputs)
                layers = report.result["layers"]
                problems = sum(bool(item["issues"]) for item in layers)
                answer = zh.SUMMARY_COUNT.format(count=len(layers))
                if problems:
                    answer += zh.SUMMARY_PROBLEMS.format(count=problems)
                answer += zh.SUMMARY_DETAILS
                descriptions = [
                    zh.SUMMARY_ITEM.format(name=item["name"], summary=item["summary"]) for item in layers
                ]
                entry.update(answer=answer, steps=job.steps, notices=descriptions, inspection=layers)
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action in ("check", "parcel_check"):
                inputs = job.files
                if not inputs:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("missing")
                    inputs, _ = self.db.files(dataset)
                if any(f.name.lower().endswith((".tif", ".tiff")) for f in inputs):
                    job.plan = Intent("raster_check", {})
                report = command(
                    "data.parcel_check" if plan.action == "parcel_check" else "data.check",
                    plan.query,
                    inputs,
                )
                issues = report.result["issues"]
                layers = report.result["layers"]
                count = sum(l.get("count", 0) for l in layers)
                if "bands" in report.result:
                    entry["bands"] = report.result["bands"]
                    answer = report.result["summary"]
                elif not issues and "summary" in report.result:
                    answer = report.result["summary"]
                elif issues:
                    details = [l["detail"] for l in layers if "detail" in l]
                    if plan.query.get("source") and details and len(issues) == 1:
                        answer = zh.PROBLEMS.format(count=1) + details[0]
                        details = details[1:]
                    else:
                        answer = zh.PROBLEMS.format(count=len(issues)) + zh.ERRORS[issues[0]]
                    if details:
                        entry["problems"] = details
                else:
                    answer = zh.INSPECTED.format(layers=len(layers), count=count)
                    if any(l.get("assumed") for l in layers):
                        answer += zh.ASSUMPTION
                if plan.query.get("source") and not issues:
                    template = zh.CHECK_CALCULATION if plan.query.get("epsg") else zh.CHECK_SOURCE
                    answer += template.format(**plan.query)
                if plan.query.get("source") and (job.files or state["pending"]):
                    entry["checkedVector"] = {"action": plan.action, "query": plan.query}
                entry.update(answer=answer, steps=job.steps, notices=report.notices, inspection=layers)
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action == "ask_grid":
                if not job.files and not state["pending"]:
                    raise Issue("missing")
                keys = (
                    ("source", "epsg", "radius")
                    if "source" in plan.query or "epsg" in plan.query
                    else ("radius",)
                )
                key_missing = next(k for k in keys if k not in plan.query)
                entry.update(
                    answer=(zh.OLD_RADIUS if ask_precise_radius else "")
                    + zh.GRID_QUESTIONS[key_missing],
                    bufferRequest=plan.query,
                    pendingOrigins=origins,
                )
                if (
                    key_missing == "epsg"
                    and plan.query.get("source") in (4490, 4326)
                    and "radius" in plan.query
                ):
                    inputs = job.files or self.db.files(state["pending"])[0]
                    guidance = execute(
                        "gis.buffer_projection",
                        {"source": plan.query["source"], "radius": plan.query["radius"]},
                        inputs,
                    )
                    if guidance.choice:
                        raise NeedsInput(guidance.choice)
                    if guidance.error:
                        scope = zh.ERRORS.get(guidance.error, zh.GUIDE_INCOMPLETE)
                        entry["answer"] = scope + entry["answer"]
                    else:
                        entry["answer"] = guidance.result["reason"] + entry["answer"]
                        if candidate := guidance.result.get("candidate"):
                            entry["options"] = [zh.GUIDE_ANSWER.format(**candidate)]
                alternatives = plan.options or (last.get("radiusOptions") if not job.files else None)
                if alternatives:
                    choices = list(alternatives)
                    labels = (
                        radius_labels(job.text, choices)
                        if plan.options
                        else last.get("radiusLabels", choices)
                    )
                    if plan.options and (rejected := excluded_radius(job.text)):
                        notice = zh.RADIUS_UNAVAILABLE.format(value=rejected)
                        entry.update(answer=notice + entry["answer"], notices=[notice])
                    entry.update(radiusOptions=choices, radiusLabels=labels)
                    if key_missing == "radius":
                        entry.update(options=choices, optionLabels=labels)
                opts.update(files=job.files, pending=True)
            elif plan.action in ("ask", "ask_buffer"):
                if not job.files and not state["pending"]:
                    raise Issue("missing")
                target = plan.query.get("site_label")
                if target:
                    entry.update(
                        pendingSite=target,
                        pendingOrigins=gis_origins(
                            plan.query,
                            job.words,
                            last.get("pendingOrigins", {}) if not job.files else {},
                            [*state["entries"], entry],
                        ),
                    )
                entry.update(
                    answer=zh.NEAR_ASK.format(site=target or zh.NEAR_REFERENCE),
                    options=zh.ASK_OPTIONS,
                    pendingBuffer=plan.action == "ask_buffer",
                )
                opts.update(files=job.files, pending=True)
            else:
                source = job.files
                demo = plan.example
                if demo:
                    source = sample_files()
                files = source
                if not files:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("missing")
                    files, demo = self.db.files(dataset)
                if plan.action == "rename":
                    if (
                        len(plan.query["title"]) > 64
                        or not plan.query["title"].strip()
                        or not plan.query["title"].isprintable()
                    ):
                        raise Issue("unknown")
                    out = {k: v for k, v in current.items() if k not in ("version", "parent", "dataset")}
                    model = (
                        HelmertQuery
                        if "variant" in plan.query
                        else SurveyQuery
                        if current.get("analysis") == "survey"
                        else ZonalQuery
                        if "zonal" in current
                        else ChangeQuery
                        if current.get("analysis") == "change"
                        else NdviQuery
                        if current.get("analysis") == "ndvi"
                        else CustomQuery
                        if "central" in plan.query
                        else UtmQuery
                        if current.get("analysis") == "projection"
                        and (is_utm(current["crs"]) or is_utm(current.get("sourceCrs", 0)))
                        else WebQuery
                        if current.get("crs") in (3857, 4326) and current.get("analysis") == "projection"
                        else GeographicQuery
                        if current.get("crs") == 4490
                        else ProjectionQuery
                        if current.get("analysis") == "projection"
                        else BufferQuery
                        if current.get("analysis") == "buffer"
                        else Query
                    )
                    out["query"] = model.model_validate(plan.query).model_dump(
                        exclude_unset=out.get("analysis") == "ndvi",
                        exclude_none=out.get("analysis") in ("near", "buffer", "projection"),
                    )
                    if out.get("analysis") in ("change", "ndvi", "survey"):
                        out["origins"] = complete_origins(
                            out, plan.query, origins, current, [*state["entries"], entry]
                        )
                    if out.get("analysis") in ("projection", "near", "buffer"):
                        params = resolved_params(out)
                        origins = request_origins(
                            params,
                            job.words,
                            len(state["entries"]) + 1,
                            current.get("origins", {}),
                            True,
                        )
                        out["origins"] = complete_origins(
                            out, params, origins, current, [*state["entries"], entry]
                        )
                    entry["answer"] = zh.RENAMED.format(title=out["query"]["title"])
                elif plan.action == "survey":
                    if "variant" not in plan.query:
                        for word in words:
                            if issue := basis_question(replacement or word):
                                uncertain.update(issue["missing"])
                                if not retrying:
                                    entry.setdefault("basisQuestions", []).append(issue)
                        if uncertain.intersection(plan.query):
                            raise Issue("survey_references")
                        if uncertain and not retrying:
                            # Invalidate only the disputed declarations in the new working copy.
                            # Subsequent explicit answers are stored with the pending input.
                            reset = {
                                attr: None
                                for key, attr in (("epsg", "source_epsg"), ("datum", "height_datum"))
                                if key in uncertain
                            }
                            job.files = source = files = [f.model_copy(update=reset) for f in files]
                    origins = survey_origins(
                        plan.query,
                        files,
                        last,
                        [*state["entries"], entry],
                        retrying=retrying,
                    )
                    response = command(
                        "survey.helmert" if "variant" in plan.query else "survey.fit", plan.query, files
                    )
                    out = response.result
                    demo = bool(out.get("demo"))
                    out.update(notices=response.notices, losses=response.losses, demo=demo)
                    out["origins"] = complete_origins(
                        out, {}, origins, current, [*state["entries"], entry]
                    )
                    entry["answer"] = (
                        zh.SPATIAL_SUMMARY.format(
                            method=zh.HELMERT_METHODS[plan.query["variant"]], **out["stats"]
                        )
                        if "variant" in plan.query
                        else zh.SURVEY_SUMMARY.format(**out["stats"])
                    )
                    stats = out["stats"]
                    if "spaceOutside" in stats:
                        entry["answer"] += zh.spatial_scope(stats["outside"], stats["spaceOutside"])
                    elif any("凸包" in word for word in words):
                        outside = [r["id"] for r in out["rows"] if r["position"] == "outside"]
                        entry["answer"] = zh.survey_distribution(
                            stats["inside"], stats["boundary"], outside, stats["maxOutside"]
                        )
                    elif stats["outside"]:
                        entry["answer"] += zh.survey_outside(
                            count=stats["outside"], distance=stats["maxOutside"]
                        )
                elif plan.action in ("project", "geographic", "web", "utm", "custom"):
                    response = command(
                        "crs." + plan.action,
                        plan.query,
                        files,
                    )
                    out = response.result
                    demo = demo or bool(out.get("demo"))
                    out.update(notices=response.notices, losses=response.losses, demo=demo)
                    out["origins"] = projection_proof(out, origins, [*state["entries"], entry])
                    if plan.action == "custom":
                        entry["answer"] = zh.CUSTOM_ANSWER.format(
                            count=out["count"], error=out["roundtripMm"], **plan.query
                        )
                        if "gaussian_height" in plan.query:
                            entry["answer"] += zh.CUSTOM_SURFACE_SHORT.format(**plan.query)
                        if "scale_factor" in plan.query:
                            entry["answer"] += zh.CUSTOM_SCALE_SHORT.format(
                                factor=plan.query["scale_factor"]
                            )
                    elif plan.action == "utm":
                        entry["answer"] = zh.UTM_ANSWER.format(
                            count=out["count"],
                            target=plan.query["title"],
                            code=out["crs"],
                            error=out["roundtripMm"],
                        )
                    elif plan.action == "web":
                        entry["answer"] = (
                            zh.WEB_ANSWER.format(
                                count=out["count"], target=plan.query["title"], error=out["roundtripMm"]
                            )
                            + zh.WEB_NOTE
                        )
                    elif plan.action == "geographic":
                        entry["answer"] = (
                            zh.ALREADY_GEO if out["sourceCrs"] == 4490 else zh.GEOGRAPHIC
                        ).format(count=out["count"], error=out["roundtripMm"])
                    else:
                        entry["answer"] = (
                            zh.PROJECTED_SIX if plan.query.get("width") == 6 else zh.PROJECTED
                        ).format(
                            count=out["count"],
                            meridian=plan.query["meridian"],
                            prefix=zh.PREFIX if plan.query["prefix"] else zh.NO_PREFIX,
                            error=out["roundtripMm"],
                        )
                    if out.get("siteExample"):
                        entry["answer"] = zh.SITE_EXAMPLE_SHORT + entry["answer"]
                else:
                    is_buffer = plan.action == "buffer"
                    response = command("gis.buffer" if is_buffer else "gis.near", plan.query, files)
                    out = response.result
                    out["origins"] = gis_origins(
                        resolved_params(out), [], origins, [*state["entries"], entry]
                    )
                    notices = response.notices
                    preset = out["origins"]["radius"].get("reason") == zh.BUFFER_PRESET
                    if preset:
                        notices.append(zh.BUFFER_PRESET)
                    elif plan.defaulted:
                        notices.insert(0, zh.DEFAULT_DISTANCE)
                    out.update(
                        notices=notices,
                        losses=response.losses,
                        demo=demo or bool(out.get("demo")),
                    )
                    mu = (
                        f"{out['mu']:,.2f}" if out["mu"] >= 0.01 or not out["mu"] else f"{out['mu']:.6g}"
                    )
                    radius_label = zh.radius_text(plan.query["radius"])
                    answer = (zh.BUFFER_ANSWER if is_buffer else zh.ANSWER).format(
                        site=plan.query.get("site_label")
                        or (
                            zh.WATER_SITE
                            if out.get("siteExample")
                            else zh.NEAR_FILE.format(**out["referenceFile"])
                        ),
                        radius=radius_label,
                        side=zh.SIDES[plan.query["side"]],
                        count=out["count"],
                        mu=mu,
                    )
                    if reference := out.get("referenceReview"):
                        answer = zh.REFERENCE_REVIEW.format(name=reference)
                    area_label = mu
                    if "displayUnit" in out:
                        area_label = converted_area_text(
                            areas.convert(out["covered"], out["displayUnit"])
                        )
                        answer = zh.GRID_AREA.format(
                            radius=radius_label,
                            side=zh.SIDES[plan.query["side"]],
                            count=out["count"],
                            value=area_label,
                            unit=out["displayUnit"],
                        )
                    if plan.query.get("source"):
                        answer += notices[0]
                    if zh.GRID_WEB in notices:
                        answer += zh.GRID_WEB
                    elif zh.GRID_MERCATOR in notices:
                        answer += zh.GRID_MERCATOR
                    if "coverageCount" in out:
                        count = out["coverageCount"]
                        answer += zh.COVERAGE_EXPORT.format(count=count) if count else zh.COVERAGE_EMPTY
                    if "uncoveredCount" in out:
                        count = out["uncoveredCount"]
                        answer += (
                            zh.UNCOVERED.format(count=count)
                            if count
                            else zh.UNCOVERED_EMPTY
                            if out["rows"]
                            else zh.UNCOVERED_NONE
                        )
                    if zh.ASSUMPTION in notices:
                        answer += zh.ASSUMPTION
                    if plan.query["side"] != "all":
                        answer += zh.SIDE_NOTE
                    if plan.buffer_zip:
                        if source or not is_buffer:
                            raise Issue("buffer_only")
                        packed = execute(
                            "gis.buffer_archive",
                            {},
                            [],
                            step,
                            workspace=ProjectRef(self.db.path, key, buffer_draft=out),
                        )
                        if packed.error:
                            if packed.error == "integrity" and len(packed.notices) == 1:
                                raise DetailedIssue(packed.error, packed.notices[0])
                            raise Issue(packed.error)
                        packed.result.pop("archive")
                        entry["bufferBundle"] = packed.result
                        out["notices"].extend(packed.notices + packed.losses)
                        template = zh.BUFFER_ZIP_REVISED if packed.losses else zh.BUFFER_ZIP_CHANGED
                        answer = template.format(
                            radius=radius_label,
                            side=zh.SIDES[plan.query["side"]],
                            count=out["count"],
                            value=area_label,
                            unit=out.get("displayUnit", zh.MU_LABEL),
                        ) + "".join(packed.losses)
                        if zh.GRID_WEB in notices:
                            answer += zh.GRID_WEB
                        elif zh.ASSUMPTION in notices:
                            answer += zh.ASSUMPTION
                        elif plan.query.get("source"):
                            answer += notices[0]
                    if (
                        is_buffer
                        and current
                        and not source
                        and current.get("displayUnit")
                        and current["query"] == out["query"]
                        and out["origins"].get("area_unit", {}).get("turn") == len(state["entries"]) + 1
                    ):
                        answer = zh.SAME_DISPLAY_UNIT.format(unit=out["displayUnit"]) + answer
                    if parcel_file := out.get("parcelFile"):
                        answer += zh.POLYGON_ROLES.format(
                            parcels=parcel_file["name"], reference=out["referenceFile"]["name"]
                        )
                    if preset:
                        answer = zh.PRESET_PREFIX + answer
                    if out.get("parcelExample"):
                        answer = (
                            zh.VECTOR_EXAMPLE_SHORT
                            if out.get("siteExample")
                            else zh.PARCEL_EXAMPLE_SHORT
                        ) + answer
                    elif out.get("siteExample"):
                        answer = zh.SITE_EXAMPLE_SHORT + answer
                    entry["answer"] = answer
                step(3)
                entry.update(steps=job.steps, notices=out["notices"])
                # A rename must preserve the entire payload apart from title and
                # title origin. The warning belongs to this turn, not the old map.
                if (
                    plan.action == "rename"
                    and out.get("analysis") == "change"
                    and rounded_threshold(out["origins"])
                ):
                    entry["answer"] += zh.RENAMED_THRESHOLD
                    entry["notices"] = [*out["notices"], zh.RENAMED_THRESHOLD]
                if (
                    plan.action == "rename"
                    and out.get("analysis") in ("near", "buffer")
                    and rounded_radius(out.get("origins", {}))
                ):
                    entry["answer"] += zh.OLD_RADIUS
                    entry["notices"] = [*out["notices"], zh.OLD_RADIUS]
                opts.update(
                    files=source,
                    output=out,
                    demo=demo,
                    command={
                        "survey": "survey.helmert" if "variant" in plan.query else "survey.fit",
                        "project": "crs.project",
                        "geographic": "crs.geographic",
                        "web": "crs.web",
                        "utm": "crs.utm",
                        "custom": "crs.custom",
                        "rename": "map.rename",
                        "buffer": "gis.buffer",
                        "query": "gis.near",
                    }[plan.action],
                )
        except NeedsInput as exc:
            choice = exc.choice
            if origins or (job.plan and job.plan.action == "survey"):
                entry["pendingOrigins"] = origins
            if job.plan and job.plan.action == "survey":
                entry["surveyParams"] = job.plan.query
            if job.plan and job.plan.action in ("query", "buffer", "change", "ask_grid", "inspect_pair"):
                entry["gisRetry"] = {
                    "action": job.plan.action,
                    "query": job.plan.query,
                    "defaulted": job.plan.defaulted,
                }
            if choice.get("layer"):
                entry["pickLayer"] = choice["layer"]
                if (
                    retrying
                    and choice.get("kind") == "gpkg_id"
                    and last.get("choiceKind") == "gpkg_layer"
                    and last.get("pickFile") == choice["name"]
                    and choice["layer"] in last["choiceValues"]
                ):
                    # Only offer layers the user actually saw for this attachment.
                    entry["otherLayers"] = [
                        name for name in last["choiceValues"] if name != choice["layer"]
                    ]
            options = choice["options"]
            entry.update(
                answer={
                    "source_epsg": zh.SURVEY_EPSG
                    if job.plan and job.plan.action == "survey"
                    else zh.CSV_SOURCE,
                    "height_datum": zh.SURVEY_HEIGHT,
                    "xy_order": zh.CSV_AXIS,
                    "gpkg_layer": zh.GPKG_ASK_LAYER,
                    "gpkg_id": zh.GPKG_ASK_ID,
                    **zh.SITE_COLUMNS,
                }.get(choice.get("kind", "codec"), zh.PICK_CODEC).format(name=choice["name"]),
                pickFile=choice["name"],
                options=list(options.values())
                if "kind" in choice
                else [k.upper() + " · " + v for k, v in options.items()],
                choiceKind=choice.get("kind", "codec"),
                choiceValues=list(options),
                retry=words,
                pendingBuffer=bool(job.plan and job.plan.action == "buffer"),
            )
            field = {"source_epsg": "epsg", "height_datum": "datum"}.get(entry["choiceKind"])
            if field is not None and field in uncertain:
                entry["answer"] = zh.SURVEY_UNVERIFIED[field].format(name=choice["name"])
                entry["options"] = []
            opts.update(files=job.files, pending=True)
        except Cancelled:
            return
        except Issue as exc:
            entry["answer"] = (
                exc.notice
                if isinstance(exc, DetailedIssue)
                else zh.ERRORS.get(str(exc), zh.ERRORS["failed"])
            )
            if not isinstance(exc, DetailedIssue) and (
                index_notice := vegetation_refusal(job.text, str(exc))
            ):
                entry["answer"] = index_notice
                if str(exc) == "split_number" and (job.files or state["pending"]):
                    opts.update(files=job.files, pending=True)
            if (
                str(exc) == "grid_roles"
                and len(job.words) == 1
                and (job.files or state["pending"])
                and not retrying
                and (options := direction_options(job.text))
            ):
                entry.update(answer=zh.DIRECTION_QUESTION, options=options)
            if (
                last.get("checkedBand")
                and not job.files
                and str(exc) in ("unknown", "scope", "params", "number", "split_number")
            ):
                entry.update(checkedBand=last["checkedBand"], pendingOrigins=last["pendingOrigins"])
                opts.update(pending=bool(state["pending"]))
            if (
                state["pending"]
                and last.get("checkedVector")
                and not job.files
                and "epsg" in unicodedata.normalize("NFKC", job.text).lower()
            ):
                entry["checkedVector"] = last["checkedVector"]
                opts.update(pending=True)
            if state["pending"] and last.get("parcelInspection") and not job.files and not job.plan:
                entry.update(
                    parcelInspection=last["parcelInspection"],
                    pendingOrigins=last.get("pendingOrigins", {}),
                )
                opts.update(pending=True)
            if state["pending"] and last.get("spatialPending") and not job.files:
                entry["spatialPending"] = last["spatialPending"]
                entry["pendingOrigins"] = last.get("pendingOrigins", {})
                opts.update(pending=True)
            if state["pending"] and last.get("pairPending") and not job.files:
                entry["pairPending"] = last["pairPending"]
                if last.get("validityPending"):
                    entry["validityPending"] = True
                entry["pendingOrigins"] = last.get("pendingOrigins", {})
                opts.update(pending=True)
            if state["pending"] and last.get("zonalPending") and not job.files:
                entry["zonalPending"] = last["zonalPending"]
                entry["pendingOrigins"] = last.get("pendingOrigins", {})
                opts.update(pending=True)
            if (
                isinstance(exc, DetailedIssue)
                and str(exc) == "crs"
                and job.plan
                and job.plan.action == "buffer"
                and not job.plan.buffer_zip
                and not job.plan.example
                and job.plan.query.get("source")
                and job.plan.query.get("epsg")
                and not job.plan.query.get("shared_crs")
                and (job.files or state["pending"])
            ):
                # The radius was resolved before checking the layer extent. Keep its evidence
                # while the user corrects the projection, without offering that radius again.
                entry.update(bufferRequest=job.plan.query, pendingOrigins=origins)
                opts.update(files=job.files, pending=True)
            elif state["pending"] and last.get("bufferRequest") and not job.files:
                entry["bufferRequest"] = last["bufferRequest"]
                entry["pendingOrigins"] = last.get("pendingOrigins", {})
                if last.get("radiusOptions"):
                    for field_name in ("radiusOptions", "radiusLabels", "options", "optionLabels"):
                        if field_name in last:
                            entry[field_name] = last[field_name]
                opts.update(pending=True)
            if state["pending"] and last.get("needNdvi") and not job.files:
                entry.update(
                    needNdvi=True,
                    pendingBands=last.get("pendingBands", {}),
                    pendingOrigins=last.get("pendingOrigins", {}),
                )
            elif (
                job.plan
                and job.plan.action == "ndvi"
                and str(exc) in {"band_range", "band_disagreement", "band_same"}
            ):
                # Resume the computation, never the rejected layer choices.
                entry.update(needNdvi=True, pendingBands={}, pendingOrigins={})
            # Keep the untouched pending input. Hide only the rejected column so the
            # next answer still has to select a specific identifier, even if just one remains.
            rejected_id = None
            if retrying and last.get("choiceKind") == "gpkg_id" and str(exc) == "gpkg_identifier":
                rejected_id = next((f.gpkg_id for f in job.files if f.name == last["pickFile"]), None)
            change_layer = bool(
                retrying
                and last.get("choiceKind") == "gpkg_id"
                and last.get("otherLayers")
                and str(exc) == "gpkg_input"
                and any(
                    f.name == last["pickFile"] and f.gpkg_layer == last.get("pickLayer")
                    for f in job.files
                )
            )
            if retrying and (
                not job.files
                or change_layer
                or (rejected_id is not None and len(last["choiceValues"]) > 1)
                or (
                    last.get("choiceKind") == "source_epsg"
                    and str(exc)
                    in {
                        "crs",
                        "prefix",
                        "csv_units",
                        "web_extent",
                        "web_datum",
                        "utm_datum",
                        "survey_extent",
                        "axes",
                        "projected_axes",
                        "source_extent",
                        "datum",
                        "metres",
                        "degrees",
                    }
                )
            ):
                entry.update(
                    {
                        k: v
                        for k, v in last.items()
                        if k
                        in {
                            "pickFile",
                            "choiceKind",
                            "choiceValues",
                            "options",
                            "codecs",
                            "retry",
                            "pendingBuffer",
                            "pendingSite",
                            "gisRetry",
                            "pickLayer",
                            "otherLayers",
                            "pendingOrigins",
                            "surveyParams",
                        }
                    }
                )
                if change_layer:
                    alternatives = entry.pop("otherLayers")
                    entry.update(
                        answer=zh.GPKG_RETRY_LAYER.format(layer=entry.pop("pickLayer")),
                        choiceKind="gpkg_layer",
                        choiceValues=alternatives,
                        options=[zh.GPKG_LAYER_OPTION.format(value=name) for name in alternatives],
                    )
                if rejected_id is not None:
                    retained = [
                        (field, option)
                        for field, option in zip(last["choiceValues"], last["options"], strict=True)
                        if field != rejected_id
                    ]
                    entry["choiceValues"] = [field for field, _ in retained]
                    entry["options"] = [option for _, option in retained]
                job.files = []
                opts.update(pending=True)
            if (
                last.get("askUtm")
                and not job.files
                and str(exc)
                in {
                    "unknown",
                    "number",
                    "utm_band",
                    "target_code",
                    "target_conflict",
                    "datum",
                    "web_datum",
                }
            ):
                entry.update(
                    askUtm=True,
                    options=last.get("options", []),
                    pendingOrigins=last.get("pendingOrigins", {}),
                )
            if (
                last.get("askMeridian")
                and not job.files
                and str(exc)
                in {"unknown", "band", "six_band", "number", "target_code", "target_conflict"}
            ):
                entry.update(
                    askMeridian=True,
                    stripWidth=last.get("stripWidth"),
                    prefix=last.get("prefix", False),
                    options=last.get("options", []),
                    pendingOrigins=last.get("pendingOrigins", {}),
                )
            if "parcelInspection" not in entry and str(exc) in {
                "number",
                "radius_range",
                "radius_dimension",
                "radius_unclear",
                "radius_conflict",
                "custom_params",
                "custom_height",
                "custom_precision",
                "custom_extent",
                "params",
                "unknown",
                "scope",
                "target_code",
                "target_conflict",
                "web_extent",
                "web_datum",
                "utm_band",
                "utm_datum",
                "metric_required",
                "grid_roles",
                "transform_missing",
                "source_conflict",
                "site_conflict",
                "zonal_metric",
                "band_repeat",
                "band_same",
                "band_range",
                "band_disagreement",
                "missing",
                "band",
                "six_band",
                "prefix",
                "axes",
                "source_extent",
                "degrees",
                "metres",
                "projected_axes",
                "points",
                "datum",
            }:
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            if (
                str(exc) in ("raster", "grid", "calibration", "pair_calibration")
                and current
                and not current.get("unavailable")
                and entry.get("files")
                and any(f.name.lower().endswith((".tif", ".tiff")) for f in job.files)
                and not opts.get("pending")
                and not entry.get("options")
            ):
                # The old result stays active. This message must not be an undoable version.
                entry["retainedVersion"] = current["version"]
                entry["answer"] += zh.RETAINED_VERSION.format(version=current["version"])
        except Exception:  # noqa: BLE001 -- isolate backend faults without exposing raw file contents
            entry["answer"] = zh.ERRORS["failed"]
        with self.lock:
            if self.jobs.get(key) is job:
                try:
                    self._save(key, job, entry, opts)
                finally:
                    self.jobs.pop(key, None)
                    job.finished.set()

    def _save(self, key: str, job: Job, entry: Json, opts: Json) -> None:
        try:
            self.db.save(key, entry, expected=job.expected, **opts)
            if job.receipt and not job.stopped.is_set():
                self._completed[key] = (job.expected.turns, job.receipt)
        except Issue as exc:
            if not isinstance(exc, (ChatReadError, ChatWriteError)) and str(exc) != "chat_changed":
                # Persist a failed result only if the same turn still owns the context.
                try:
                    self.db.save(
                        key,
                        {"user": entry["user"], "answer": zh.ERRORS.get(str(exc), zh.ERRORS["failed"])},
                        expected=job.expected,
                        pending=bool(job.expected.pending),
                    )
                    return
                except Issue as error:
                    exc = error
            # Remember only the cause and receipt in the submitting service.
            # The text and files stay with the editor until the user retries.
            reason = str(exc) if str(exc) in {"chat_changed", "write_failed"} else "save_mismatch"
            self._unsaved[key] = (reason, job.receipt)
