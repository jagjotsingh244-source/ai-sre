"""The live server: one app that answers the API, works on the cases and hands out the page."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from aisre.dashboard import doors
from aisre.foundation import api
from aisre.foundation.cases import work_on
from aisre.foundation.settings import Settings, load_settings
from aisre.intake.check import AlarmRefused
from aisre.intake.worker import Work, Worker
from aisre.timeline.langfuse import sender
from aisre.timeline.saved import Saved
from aisre.timeline.store import DatabaseDown, Store

PAGE = Path(__file__).parents[1] / "dashboard" / "dist"


def create_app(settings: Settings | None = None, work: Work | None = None, database_wait: float = 8) -> FastAPI:
    settings = settings or load_settings()

    @asynccontextmanager
    async def running(app: FastAPI) -> AsyncIterator[None]:
        with Store(settings.database_url.get_secret_value(), database_wait) as store:
            app.state.store = store
            app.state.worker = Worker(store, work or partial(work_on, settings=settings), sender(settings))
            app.state.worker.start()
            yield
            app.state.worker.close()

    app = FastAPI(title="AI SRE", docs_url=None, redoc_url=None, openapi_url=None, lifespan=running)
    app.state.settings, app.state.saved = settings, Saved()
    app.include_router(doors.router)
    app.include_router(api.router)

    @app.exception_handler(AlarmRefused)
    def alarm_refused(_: Request, refused: AlarmRefused) -> JSONResponse:
        return JSONResponse({"detail": refused.reasons}, 422)

    @app.exception_handler(DatabaseDown)
    def database_down(_: Request, down: DatabaseDown) -> JSONResponse:
        return JSONResponse({"detail": str(down)}, 503)

    @app.get("/api/hello")
    def hello() -> str:
        return "I'm here"

    if PAGE.is_dir():
        app.mount("/", StaticFiles(directory=PAGE, html=True))
    return app
