"""The live server: one app that answers the API and hands out the page."""

from fastapi import FastAPI

from aisre.foundation.settings import Settings, load_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    app = FastAPI(title="AI SRE", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/hello")
    def hello() -> str:
        return "I'm here"

    return app
