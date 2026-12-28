import shutil
import subprocess
import tempfile
import uuid
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.settings import Settings
from aisre.gateway import gemini
from aisre.gateway.door import NoAnswer

PASSCODE = "a-long-test-passcode"


@pytest.fixture
def settings(database):
    return Settings(_env_file=None, passcode=PASSCODE, database_url=database)


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    """No test may ask the real AI: it costs money. Without a fake one, the AI is simply down."""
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
    """A throwaway Postgres of our own, reached through a file. It never touches the one on this Mac or Neon."""
    folder = Path(tempfile.mkdtemp(prefix="pg", dir="/tmp"))  # a short path, or the file's name gets too long
    run = lambda *command: subprocess.run(command, check=True, capture_output=True, timeout=30)
    run("initdb", "-D", folder / "data", "-A", "trust", "-U", "test", "-E", "UTF8", "--locale", "C", "--no-sync")
    run("pg_ctl", "-D", folder / "data", "-w", "-l", folder / "log", "-o", f"-k {folder} -c listen_addresses='' -F", "start")
    yield f"postgresql://test@/{{}}?host={folder}"
    run("pg_ctl", "-D", folder / "data", "-m", "immediate", "stop")
    shutil.rmtree(folder)


@pytest.fixture
def database(postgres):
    """A fresh, empty database for each test."""
    name = "t" + uuid.uuid4().hex
    with psycopg.connect(postgres.format("postgres"), autocommit=True) as connection:
        connection.execute(f"create database {name}")
    return postgres.format(name)
