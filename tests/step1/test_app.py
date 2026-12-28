from fastapi.testclient import TestClient

from aisre.foundation.app import create_app


def test_the_app_says_it_is_here():
    answer = TestClient(create_app()).get("/api/hello")
    assert answer.status_code == 200
    assert answer.json() == "I'm here"
