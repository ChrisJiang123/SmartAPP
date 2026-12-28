import threading
from collections.abc import Callable
from dataclasses import dataclass, field

from sa_spec import zh
from sa_spec.models import File, GeographicQuery, Issue, Json, ProjectionQuery, Query
from sa_tools.project import Project
from sa_tools.registry import execute, sample_files

from sa_agent.intent import Intent, parse


class NeedsEncoding(Exception):
    def __init__(self, choice: Json):
        self.choice = choice


class Cancelled(Exception):
    pass


@dataclass
class Job:
    text: str
    files: list[File]
    words: list[str]
    steps: list[str] = field(default_factory=list)
    stopped: threading.Event = field(default_factory=threading.Event)
    plan: Intent | None = None


class Service:
    def __init__(self, db: Project) -> None:
        self.db = db
        self.jobs: dict[str, Job] = {}
        self.lock = threading.RLock()
        self.planner: Callable[[str, Json | None, bool], Intent] = parse

    def state(self, key: str) -> Json:
        with self.lock:
            job = self.jobs.get(key)
            result = self.db.read(key)
            result["busy"] = {"words": job.words, "steps": job.steps} if job else None
            return result

    def stop(self, key: str) -> None:
        with self.lock:
            job = self.jobs.pop(key, None)
            if job:
                job.stopped.set()
                self.db.save(key, {"user": "\n".join(job.words), "answer": zh.ERRORS["stopped"]})

    def submit(self, key: str, text: str, files: list[File]) -> None:
        with self.lock:
            state = self.db.read(key)
            prior = self.jobs.get(key)
            job = Job(text, files, [text])
            if prior:
                prior.stopped.set()
                job.words = [*prior.words, text]
                if not files:
                    job.files = prior.files
                    job.text = "，".join(job.words)
            self.jobs[key] = job
            threading.Thread(target=self._run, args=(key, job, state), daemon=True).start()

    def _run(self, key: str, job: Job, state: Json) -> None:
        def step(i: int) -> None:
            with self.lock:
                if job.stopped.is_set():
                    raise Cancelled
                steps = (
                    zh.PROJECT_STEPS
                    if job.plan and job.plan.action in ("project", "geographic", "ask_meridian")
                    else zh.STEPS
                )
                job.steps.append(steps[i])

        entry: Json = {"user": "\n".join(job.words), "files": [f.name for f in job.files]}
        opts: Json = {}
        current = state["current"]
        try:
            previous = current["query"] if current and not state["pending"] else None
            words = job.words
            last = state["entries"][-1] if state["entries"] else {}
            retrying = bool(
                state["pending"]
                and not job.files
                and last.get("retry")
                and job.text in last.get("options", [])
            )
            if retrying:
                inputs, _ = self.db.files(state["pending"])
                chosen = last["options"].index(job.text)
                codec = last["codecs"][chosen]
                job.files = [
                    f.model_copy(update={"codec": codec}) if f.name == last["pickFile"] else f
                    for f in inputs
                ]
                words = last["retry"]
            if not job.files and last.get("askMeridian"):
                previous = {"needMeridian": True, "prefix": last.get("prefix", False)}
            plan = self.planner(words[0], previous, bool(job.files))
            for extra in words[1:]:
                updated = self.planner(extra, plan.query or previous, False)
                plan = Intent(
                    updated.action, updated.query, plan.example or updated.example, updated.defaulted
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
                    plan.query | {"title": plan.query["title"] if previous else zh.BUFFER_TITLE},
                    plan.example,
                    plan.defaulted,
                )
            job.plan = plan
            if plan.action == "undo":
                if not current:
                    raise Issue("undo")
                entry["answer"] = (
                    zh.RESTORED.format(version=current["parent"]) if current["parent"] else zh.RESET
                )
                opts["undo"] = True
            elif plan.action == "redo":
                entry["answer"] = zh.RESTORED.format(version=self.db.redo_target(key))
                opts["redo"] = True
            elif plan.action == "ask_crs":
                if not job.files and not state["pending"] and not current:
                    raise Issue("missing")
                entry.update(answer=zh.ASK_CRS, options=zh.CRS_CHOICES)
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action == "ask_meridian":
                inputs = job.files
                if not inputs:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("missing")
                    inputs, _ = self.db.files(dataset)
                report = execute("crs.suggest", {}, inputs, step)
                if report.choice:
                    raise NeedsEncoding(report.choice)
                if report.error:
                    raise Issue(report.error)
                cm = report.result["meridian"]
                options = [zh.CRS_CHOICES[0]]
                answer = zh.ASK_BAND_EDGE
                if cm is not None:
                    answer = zh.ASK_MERIDIAN.format(meridian=cm, zone=cm // 3)
                    options.insert(0, zh.BAND_OPTION.format(meridian=cm))
                entry.update(
                    answer=answer, options=options, askMeridian=True, prefix=plan.query["prefix"]
                )
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action == "check":
                inputs = job.files
                if not inputs:
                    dataset = state["pending"] or (current and current["dataset"])
                    if not dataset:
                        raise Issue("missing")
                    inputs, _ = self.db.files(dataset)
                report = execute("data.check", {}, inputs, step)
                if report.choice:
                    raise NeedsEncoding(report.choice)
                if report.error:
                    raise Issue(report.error)
                issues = report.result["issues"]
                layers = report.result["layers"]
                count = sum(l.get("count", 0) for l in layers)
                if issues:
                    answer = zh.PROBLEMS.format(count=len(issues)) + zh.ERRORS[issues[0]]
                else:
                    answer = zh.INSPECTED.format(layers=len(layers), count=count)
                    if any(l.get("assumed") for l in layers):
                        answer += zh.ASSUMPTION
                entry.update(answer=answer, steps=job.steps, notices=report.notices, inspection=layers)
                opts.update(files=job.files, pending=bool(job.files or state["pending"]))
            elif plan.action in ("ask", "ask_buffer"):
                if not job.files and not state["pending"]:
                    raise Issue("missing")
                entry.update(
                    answer=zh.ERRORS["need"],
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
                        GeographicQuery
                        if current.get("crs") == 4490
                        else ProjectionQuery
                        if current.get("analysis") == "projection"
                        else Query
                    )
                    out["query"] = model.model_validate(plan.query).model_dump()
                    entry["answer"] = zh.RENAMED.format(title=out["query"]["title"])
                elif plan.action in ("project", "geographic"):
                    response = execute(
                        "crs.project" if plan.action == "project" else "crs.geographic",
                        plan.query,
                        files,
                        step,
                    )
                    if response.choice:
                        raise NeedsEncoding(response.choice)
                    if response.error:
                        raise Issue(response.error)
                    out = response.result
                    out.update(notices=response.notices, losses=response.losses, demo=demo)
                    if plan.action == "geographic":
                        entry["answer"] = (
                            zh.ALREADY_GEO if out["sourceCrs"] == 4490 else zh.GEOGRAPHIC
                        ).format(count=out["count"], error=out["roundtripMm"])
                    else:
                        entry["answer"] = zh.PROJECTED.format(
                            count=out["count"],
                            meridian=plan.query["meridian"],
                            prefix=zh.PREFIX if plan.query["prefix"] else zh.NO_PREFIX,
                            error=out["roundtripMm"],
                        )
                else:
                    is_buffer = plan.action == "buffer"
                    response = execute(
                        "gis.buffer" if is_buffer else "gis.near", plan.query, files, step
                    )
                    if response.choice:
                        raise NeedsEncoding(response.choice)
                    if response.error:
                        raise Issue(response.error)
                    out = response.result
                    notices = response.notices
                    if plan.defaulted:
                        notices.insert(0, zh.DEFAULT_DISTANCE)
                    out.update(notices=notices, losses=response.losses, demo=demo)
                    mu = (
                        f"{out['mu']:,.2f}" if out["mu"] >= 0.01 or not out["mu"] else f"{out['mu']:.6g}"
                    )
                    answer = (zh.BUFFER_ANSWER if is_buffer else zh.ANSWER).format(
                        radius=plan.query["radius"],
                        side=zh.SIDES[plan.query["side"]],
                        count=out["count"],
                        mu=mu,
                    )
                    if zh.ASSUMPTION in notices:
                        answer += zh.ASSUMPTION
                    if plan.query["side"] != "all":
                        answer += zh.SIDE_NOTE
                    entry["answer"] = answer
                step(3)
                entry.update(steps=job.steps, notices=out["notices"])
                opts.update(
                    files=source,
                    output=out,
                    demo=demo,
                    command={
                        "project": "crs.project",
                        "geographic": "crs.geographic",
                        "rename": "map.rename",
                        "buffer": "gis.buffer",
                        "query": "gis.near",
                    }[plan.action],
                )
        except NeedsEncoding as exc:
            choice = exc.choice
            options = choice["options"]
            entry.update(
                answer=zh.PICK_CODEC.format(name=choice["name"]),
                pickFile=choice["name"],
                options=[k.upper() + " · " + v for k, v in options.items()],
                codecs=list(options),
                retry=words,
                pendingBuffer=bool(job.plan and job.plan.action == "buffer"),
            )
            opts.update(files=job.files, pending=True)
        except Cancelled:
            return
        except Issue as exc:
            entry["answer"] = zh.ERRORS.get(str(exc), zh.ERRORS["failed"])
            if last.get("askMeridian") and not job.files and str(exc) in {"unknown", "band", "number"}:
                entry.update(
                    askMeridian=True, prefix=last.get("prefix", False), options=last.get("options", [])
                )
            if str(exc) in {
                "number",
                "params",
                "unknown",
                "scope",
                "missing",
                "band",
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
        except Exception:  # noqa: BLE001 -- isolate backend faults without exposing raw file contents
            entry["answer"] = zh.ERRORS["failed"]
        with self.lock:
            if self.jobs.get(key) is job:
                try:
                    self.db.save(key, entry, **opts)
                finally:
                    self.jobs.pop(key, None)
