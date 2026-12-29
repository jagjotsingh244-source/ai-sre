import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.settings import Settings
from aisre.gateway import gemini
from aisre.gateway.door import NoAnswer
from aisre.proof.throwaway import throwaway_postgres

PASSCODE = "a-long-test-passcode"


@pytest.fixture
def settings(database):
    # What the project really paid so far isn't a test's business. Past $15 every case would start with a warning
    return Settings(_env_file=None, passcode=PASSCODE, database_url=database, usd_spent_outside=0, tool_seconds=None, ai_waits_minutes=())  # the tests of step 9 switch both on


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch, request):
    """No test may ask the real AI: it costs money. Without a fake one, the AI is simply down. Only the ones marked "real" may, and they never run by themselves."""
    if request.node.get_closest_marker("real"):
        return

    def nobody(*_):
        raise NoAnswer("the tests have no AI", again=False)

    monkeypatch.setattr(gemini, "_send", nobody)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        yield client


@pytest.fixture
def signed_in(client):
    assert client.post("/api/passcode", content=PASSCODE).status_code == 204
    return client


@pytest.fixture(scope="session")
def postgres():
    with throwaway_postgres() as address:
        yield address


@pytest.fixture
def database(postgres):
    """A fresh, empty database for each test."""
    name = "t" + uuid.uuid4().hex
    with psycopg.connect(postgres.format("postgres"), autocommit=True) as connection:
        connection.execute(f"create database {name}")
    return postgres.format(name)
