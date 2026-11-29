import re
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import Response

from agentforge.config import Settings
from agentforge.models import Artifact, Event, Run, SubmitRun
from agentforge.store import Conflict, Store


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    approved: bool


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.prepare()
    store = Store(settings.data_dir / "business.sqlite3")
    app = FastAPI(title="AgentForge offline API", version="0.1.0")

    @app.middleware("http")
    async def local_access(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Exact authorities prevent DNS rebinding and cross-site mutation, including forms.
        allowed = r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?"
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if (
            not (
                re.fullmatch(allowed, host)
                or (host == "testserver" and request.client and request.client.host == "testclient")
            )
            or (origin is not None and origin != f"http://{host}")
            or request.headers.get("sec-fetch-site") == "cross-site"
        ):
            return JSONResponse(status_code=403, content={"detail": "Local origin required"})
        return await call_next(request)

    @app.exception_handler(KeyError)
    async def missing(request: Request, exc: KeyError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": "Run not found"})

    @app.exception_handler(Conflict)
    async def conflict(request: Request, exc: Conflict) -> JSONResponse:
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @app.post("/runs", response_model=Run, status_code=201)
    def submit(body: SubmitRun) -> Run:
        return store.create(body.issue_url)

    @app.get("/runs", response_model=list[Run])
    def runs(limit: int = Query(100, ge=1, le=100), offset: int = Query(0, ge=0)) -> list[Run]:
        return store.list_runs(limit, offset)

    @app.get("/runs/{run_id}", response_model=Run)
    def detail(run_id: str) -> Run:
        return store.get(run_id)

    @app.get("/runs/{run_id}/events", response_model=list[Event])
    def events(
        run_id: str, after: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=100)
    ) -> list[Event]:
        return store.events(run_id, after, limit)

    @app.get("/runs/{run_id}/artifacts", response_model=list[Artifact])
    def artifacts(run_id: str) -> list[Artifact]:
        return store.artifacts(run_id)

    @app.post("/runs/{run_id}/cancel", response_model=Run)
    def cancel(run_id: str) -> Run:
        return store.cancel(run_id)

    @app.post("/runs/{run_id}/resume", response_model=Run)
    def resume(run_id: str) -> Run:
        run = store.get(run_id)
        if run.provider != "fake" or run.error in {"cleanup_unconfirmed", "model_interrupted"}:
            raise Conflict("External execution requires manual inspection")
        return store.resume(run_id)

    @app.get("/runs/{run_id}/review")
    def review(run_id: str) -> dict[str, Any]:
        return store.review(run_id)

    @app.post("/runs/{run_id}/decision", response_model=Run)
    def decide(run_id: str, body: Decision) -> Run:
        return store.decide(run_id, body.digest, body.approved)

    @app.post("/runs/{run_id}/publish")
    def publish_run(run_id: str, body: Decision) -> dict[str, Any]:
        from agentforge.publisher import publish

        if not body.approved:
            raise Conflict("Explicit approval required")
        return publish(store, settings.data_dir, run_id, body.digest)

    frontend = Path(__file__).resolve().parents[1] / "frontend" / "dist"
    if frontend.is_dir():
        app.mount("/assets", StaticFiles(directory=frontend / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def page() -> FileResponse:
            return FileResponse(frontend / "index.html")

    return app
