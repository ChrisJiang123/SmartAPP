import base64
import mimetypes
import secrets
from pathlib import Path
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, field_validator
from sa_agent.work import Service
from sa_gateway.vault import Preferences, Vault
from sa_runtime.planner import Planner
from sa_spec import zh
from sa_spec.models import MAX_FILES, File, Issue, Json, Strict
from sa_spec.settings import read_settings
from sa_tools.open_project import open_existing, retention_file
from sa_tools.project import ChatReadError, Project, ProjectRef
from sa_tools.registry import execute
from sa_tools.retention import Retention, RetentionChoice


class Clearance(Strict):
    ticket: str = Field(pattern=r"^[a-f0-9]{64}$")


class Attachments(Strict):
    files: list[File] = Field(default_factory=list, max_length=MAX_FILES)

    @field_validator("files")
    @classmethod
    def direct_inputs(cls, files: list[File]) -> list[File]:
        if any(f.archive is not None for f in files):
            raise ValueError
        return files


class ChatSearch(Strict):
    locate: bool = False
    text: str = Field(min_length=1, max_length=2000)


class Turn(Attachments):
    text: str = Field(min_length=1, max_length=2000)
    seen: int | None = Field(default=None, ge=0)
    after: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}$")


def create_app(
    folder: Path, origin: str, secret: str, static: Path | None = None, *, project: Path | None = None
) -> FastAPI:
    default = folder / "SmartApp.smartapp"
    selected = (
        open_existing(project)
        if project is not None
        else Project(default, legacy=folder / "project.smartapp")
    )
    service = Service(selected)
    setting = (
        retention_file(folder, project)
        if project is not None and project.resolve() != default.resolve()
        else None
    )
    retention = Retention(service.db.path, setting=setting)
    vault = Vault(folder)
    service.planner = Planner(vault)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.service = service

    @app.middleware("http")
    async def guard(request: Request, call_next: Any) -> Response:
        headers = request.headers
        supplied = headers.get("authorization", "")
        if (
            "http://" + headers.get("host", "") != origin
            or headers.get("origin", origin) != origin
            or request.method != "GET"
            and "origin" not in headers
            or not secrets.compare_digest(supplied.encode(), ("Bearer " + secret).encode())
        ):
            return Response(status_code=403)
        response: Response = await call_next(request)
        response.headers["content-security-policy"] = (
            "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
        )
        response.headers["cache-control"] = "no-store"
        response.headers["x-content-type-options"] = "nosniff"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, exc: RequestValidationError) -> Response:
        return Response(status_code=422)

    @app.get("/api/project")
    def project_info() -> Json:
        return {"name": selected.path.parent.stem}

    async def unique_settings(request: Request) -> None:
        # Reject duplicate keys before interpreting an opt-in or consuming its review ticket.
        try:
            read_settings(await request.body())
        except ValueError as exc:
            raise HTTPException(422) from exc

    @app.get("/api/preferences")
    def preferences(recovery: bool = False) -> Json:
        try:
            return vault.get()
        except ValueError as exc:
            if recovery:
                return {"invalid": True}
            raise HTTPException(409) from exc
        except OSError as exc:
            raise HTTPException(409) from exc

    @app.post("/api/preferences", dependencies=[Depends(unique_settings)])
    def save_preferences(prefs: Preferences) -> Json:
        try:
            return vault.save(prefs)
        except ValueError as exc:
            raise HTTPException(422) from exc

    @app.exception_handler(ChatReadError)
    async def cannot_read(_: Request, exc: ChatReadError) -> JSONResponse:
        return JSONResponse({}, status_code=409)

    @app.exception_handler(KeyError)
    async def missing(_: Request, exc: KeyError) -> JSONResponse:
        return JSONResponse({}, status_code=404)

    @app.get("/api/records/retention")
    def retention_status() -> Json:
        return retention.status()

    @app.post("/api/records/retention", dependencies=[Depends(unique_settings)])
    def configure_retention(choice: RetentionChoice) -> Json:
        try:
            return retention.configure(choice)
        except (ValueError, OSError) as exc:
            raise HTTPException(409) from exc

    @app.post("/api/records/review")
    def review_records() -> Json:
        try:
            return service.records()
        except Issue as exc:
            raise HTTPException(409) from exc

    @app.post("/api/records/clear", dependencies=[Depends(unique_settings)])
    def clear_records(request: Clearance) -> Json:
        try:
            return service.records(request.ticket)
        except Issue as exc:
            raise HTTPException(409) from exc

    @app.post("/api/attachments/summary")
    def attachment_summary(batch: Attachments) -> Json:
        if not batch.files:
            raise HTTPException(422)
        report = execute("data.summary", {}, batch.files)
        if report.error:
            return {"issues": [report.error], "summary": zh.ERRORS[report.error], "layers": []}
        return report.result

    @app.get("/api/chats")
    def chats() -> list[Json]:
        return service.db.chats()

    @app.post("/api/chats")
    def create() -> Json:
        return service.state(service.db.create())

    @app.post("/api/chats/search")
    def search_chats(query: ChatSearch) -> Json:
        return service.db.search_chats(query.text, locate=query.locate)

    @app.get("/api/chats/{key}")
    def read(key: str, request: Request, response: Response) -> Json:
        wait = request.headers.get("X-SmartApp-Wait")
        if wait in ("turn", "progress"):
            service.wait_for_turn(key, follow_up=wait == "progress")
        state = service.state(key, strict_result=True)
        if wait == "turn" and state["busy"]:
            response.headers["X-SmartApp-Wait"] = "progress"
        return state

    @app.get("/api/chats/{key}/version/{num}")
    def version(key: str, num: int) -> Json:
        if not 0 < num < 2**63:
            raise HTTPException(404)
        try:
            result = service.db.read(key, num, review=True)
        except Issue as exc:
            raise ChatReadError("integrity") from exc
        if result["current"] is None:
            raise HTTPException(404)
        return result

    @app.get("/api/chats/{key}/version/{num}/survey")
    def survey_files(key: str, num: int, sha256: str) -> Response:
        return archive_response("survey.archive", "survey", key, num, sha256)

    @app.get("/api/chats/{key}/version/{num}/ndvi")
    def ndvi_files(key: str, num: int, sha256: str) -> Response:
        return archive_response("rs.ndvi_archive", "NDVI", key, num, sha256)

    @app.get("/api/chats/{key}/version/{num}/buffer")
    def buffer_files(key: str, num: int, sha256: str) -> Response:
        return archive_response("gis.buffer_archive", "buffer", key, num, sha256)

    def archive_response(command: str, label: str, key: str, num: int, sha256: str) -> Response:
        report = execute(command, {"version": num}, [], workspace=ProjectRef(service.db.path, key))
        if report.error:
            raise HTTPException(409 if report.error == "integrity" else 404)
        if sha256 != report.result["sha256"]:
            raise HTTPException(409)
        return Response(
            content=base64.b64decode(report.result["archive"], validate=True),
            media_type="application/zip",
            headers={"content-disposition": f'attachment; filename="SmartApp-{label}-v{num}.zip"'},
        )

    @app.get("/api/chats/{key}/version/{num}/coverage")
    def coverage(key: str, num: int) -> Response:
        return vector_response(key, num, True)

    @app.get("/api/chats/{key}/version/{num}/uncovered")
    def uncovered(key: str, num: int) -> Response:
        return vector_response(key, num, False)

    def vector_response(key: str, num: int, covered: bool) -> Response:
        name = "coverage" if covered else "uncovered"
        if not 0 < num < 2**63:
            raise HTTPException(404)
        try:
            data = service.db.vector_file(key, num, coverage=covered)
        except Issue as exc:
            raise HTTPException(409) from exc
        return Response(
            content=data,
            media_type="application/geopackage+sqlite3",
            headers={"content-disposition": f'attachment; filename="{name}.gpkg"'},
        )

    @app.get("/api/chats/{key}/version/{num}/raster")
    def raster(key: str, num: int, archive: bool = False) -> Response:
        if not 0 < num < 2**63:
            raise HTTPException(404)
        try:
            data = service.db.raster(key, num, archive=archive)
        except Issue as exc:
            raise HTTPException(409) from exc
        return Response(
            content=data,
            media_type="application/zip" if archive else "image/tiff",
            headers={
                "content-disposition": f'attachment; filename="SmartApp-change-v{num}.zip"'
                if archive
                else f'attachment; filename="SmartApp-NDVI-v{num}.tif"'
            },
        )

    @app.post("/api/chats/{key}/say")
    def say(key: str, turn: Turn) -> Json:
        if not turn.text.strip():
            raise HTTPException(422)
        receipt = service.submit(
            key, turn.text.strip(), turn.files, seen=turn.seen, after=turn.after, strict_result=True
        )
        result = service.state(key, strict_result=True)
        if receipt is not None:
            result["receipt"], result["acceptedAt"] = receipt
        return result

    @app.post("/api/chats/{key}/stop")
    def stop(key: str) -> Json:
        service.stop(key)
        return service.state(key, strict_result=True)

    if static:
        mimetypes.add_type("text/javascript", ".js")
        mimetypes.add_type("text/css", ".css")
        app.mount("/", StaticFiles(directory=static, html=True))
    return app
