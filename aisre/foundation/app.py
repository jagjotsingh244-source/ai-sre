"""The live server: one app that answers the API and hands out the page."""

from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(title="AI SRE", docs_url=None, redoc_url=None, openapi_url=None)

    @app.get("/api/hello")
    def hello() -> str:
        return "I'm here"

    return app
