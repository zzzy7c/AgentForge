from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from agentforge.config import Settings
from agentforge.models import Artifact, Event, Run, SubmitRun
from agentforge.store import Conflict, Store


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    settings.prepare()
    store = Store(settings.data_dir / "business.sqlite3")
    app = FastAPI(title="AgentForge offline API", version="0.1.0")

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
        return store.resume(run_id)

    return app
