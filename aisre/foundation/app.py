"""The live server: one app that answers the API, works on the cases and hands out the page."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from aisre.approvals.approvals import Approvals
from aisre.dashboard import doors
from aisre.dispatcher.dispatcher import Dispatcher
from aisre.foundation import api
from aisre.foundation.cases import work_on
from aisre.foundation.forms import Case, State
from aisre.foundation.settings import Settings, load_settings
from aisre.gateway.door import Send
from aisre.intake.check import AlarmRefused
from aisre.intake.worker import Work, Worker
from aisre.lab.lab import Room
from aisre.lab.room import in_a_room
from aisre.lab.worker import Lab
from aisre.proof.fingerprint import PASSES, why_not
from aisre.recovery.watch import Recoveries
from aisre.shop.client import live_version, look
from aisre.shop.watch import Watch
from aisre.timeline.saved import Saved
from aisre.timeline.store import DatabaseDown, Store

PAGE = Path(__file__).parents[1] / "dashboard" / "dist"


def _passed(work: Work, no: str | None) -> Work:
    """no: why this model with these prompts may not work on any case. Then each case says so on its page, and no AI is asked."""
    def careful(case: Case, store: Store) -> State:
        if no is None:
            return work(case, store)
        store.add_step(case.number, "stopped", seconds=0, text=no)
        return "stopped"
    return careful


def _way(store: Store, settings: Settings, send: Send | None, no: str | None) -> Worker:
    """One setting decides who takes care of a case after a crash: Temporal, or whoever presses "Try again"."""
    if settings.temporal_address is None:
        return Worker(store, _passed(partial(work_on, settings=settings, send=send), no), settings.cases_at_once)
    from aisre.run.temporal import Temporal  # only here, because the live server doesn't have it
    return Worker(store, _passed(Temporal(store, settings, send).work_on, no), settings.cases_at_once, settings.restarts_per_case)


def create_app(settings: Settings | None = None, work: Work | None = None, database_wait: float = 8, send: Send | None = None, room: Room = in_a_room,
               passes: Path = PASSES) -> FastAPI:
    """work: what happens with a case, for tests. send: another way to the AI, such as a fake one. room: another place for the fix lab, for tests.
    passes: what has passed the locked test set. A fake AI is no model, so it needs no pass."""
    settings = settings or load_settings()
    not_passed = None if work or send else why_not(settings, passes)

    @asynccontextmanager
    async def running(app: FastAPI) -> AsyncIterator[None]:
        with Store(settings.database_url.get_secret_value(), database_wait, settings.server) as store:
            app.state.store = store
            app.state.worker = Worker(store, work, settings.cases_at_once) if work else _way(store, settings, send, not_passed)
            app.state.worker.start()
            app.state.watch = Watch(store, app.state.worker, settings)
            app.state.lab = Lab(store, settings, room)
            app.state.approvals = Approvals(store, settings, partial(live_version, settings))
            app.state.recoveries = Recoveries(store, settings, partial(look, settings))
            dispatcher = Dispatcher(store, settings)
            if settings.practice_shop is not None:
                app.state.watch.start()
                app.state.lab.start()
                dispatcher.start()
                app.state.recoveries.start()
            yield
            app.state.recoveries.close()
            dispatcher.close()
            app.state.lab.close()
            app.state.watch.close()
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
