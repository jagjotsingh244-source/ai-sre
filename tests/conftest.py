import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.settings import Settings

PASSCODE = "a-long-test-passcode"


@pytest.fixture
def settings():
    return Settings(_env_file=None, passcode=PASSCODE, database_url="postgresql://localhost/test")


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        yield client
