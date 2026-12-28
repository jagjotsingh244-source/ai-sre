"""The live server: one app that answers the API and hands out the page."""

import asyncio
from pathlib import Path

from fastapi import Depends, FastAPI, Query
from fastapi.staticfiles import StaticFiles

from aisre.dashboard import doors
from aisre.foundation.settings import Settings, load_settings

PAGE = Path(__file__).parents[1] / "dashboard" / "dist"


def create_app(settings: Settings | None = None) -> FastAPI:
    app = FastAPI(title="AI SRE", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings or load_settings()
    app.include_router(doors.router)

    @app.get("/api/hello")
    def hello() -> str:
        return "I'm here"

    # Only until alarms can be sent: shows that the server keeps working after it answered.
    app.state.background = "not started"

    async def work(seconds: int) -> None:
        app.state.background = "working"
        # Many short naps: a server that gets frozen can't finish them in time.
        for _ in range(seconds * 10):
            await asyncio.sleep(0.1)
        app.state.background = "finished"

    @app.post("/api/background-test", status_code=202, dependencies=[Depends(doors.needs_passcode)])
    async def start_background_test(seconds: int = Query(30, ge=1, le=120)) -> str:
        app.state.background = "working"
        app.state.task = asyncio.create_task(work(seconds))
        return "working"

    @app.get("/api/background-test")
    def background_test() -> str:
        return app.state.background

    if PAGE.is_dir():
        app.mount("/", StaticFiles(directory=PAGE, html=True))
    return app
