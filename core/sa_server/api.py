import mimetypes
import secrets
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from sa_agent.work import Service
from sa_spec.models import File, Json, Strict
from sa_tools.project import Project


class Turn(Strict):
    text: str = Field(min_length=1, max_length=2000)
    files: list[File] = Field(default_factory=list, max_length=2)


def create_app(folder: Path, origin: str, secret: str, static: Path | None = None) -> FastAPI:
    service = Service(Project(folder / "project.smartapp"))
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

    @app.exception_handler(KeyError)
    async def missing(_: Request, exc: KeyError) -> JSONResponse:
        return JSONResponse({}, status_code=404)

    @app.get("/api/chats")
    def chats() -> list[Json]:
        return service.db.chats()

    @app.post("/api/chats")
    def create() -> Json:
        return service.state(service.db.create())

    @app.get("/api/chats/{key}")
    def read(key: str) -> Json:
        return service.state(key)

    @app.get("/api/chats/{key}/version/{num}")
    def version(key: str, num: int) -> Json:
        result = service.db.read(key, num)
        if result["current"] is None:
            raise HTTPException(404)
        return result

    @app.post("/api/chats/{key}/say")
    def say(key: str, turn: Turn) -> Json:
        if not turn.text.strip():
            raise HTTPException(422)
        service.submit(key, turn.text.strip(), turn.files)
        return service.state(key)

    @app.post("/api/chats/{key}/stop")
    def stop(key: str) -> Json:
        service.stop(key)
        return service.state(key)

    if static:
        mimetypes.add_type("text/javascript", ".js")
        mimetypes.add_type("text/css", ".css")
        app.mount("/", StaticFiles(directory=static, html=True))
    return app
