import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from tests.conftest import PASSCODE
from tests.step1 import examples
from tests.step1.test_worker import until

COMPLAINT = json.loads(Path("environment/incidents/INC-013/alert.json").read_text())


def stopped(client, number):
    return client.get(f"/api/cases/{number}").json()["case"]["state"] == "stopped"


def test_send_list_and_read(signed_in):
    answer = signed_in.post("/api/cases", json=examples.ALARM)
    assert (answer.status_code, answer.json()) == (201, {"number": 1, "new": True})
    answer = signed_in.post("/api/cases", json=examples.ALARM)
    assert (answer.status_code, answer.json()) == (200, {"number": 1, "new": False})
    until(lambda: stopped(signed_in, 1))
    signed_in.cookies.clear()  # reading is for everybody
    one = signed_in.get("/api/cases/1").json()
    assert set(one) == {"case", "steps", "receipts", "causes", "reports", "hidden", "fix", "lab", "approval", "recovery", "memory", "alarms"}
    assert signed_in.get("/api/cases").json() == [one["case"]]
    assert one["case"]["alarm"]["alerts"][0]["service"] == "checkout"


def test_a_stopped_case_can_be_started_again(signed_in):
    signed_in.post("/api/cases", json=examples.ALARM)
    until(lambda: stopped(signed_in, 1))
    steps = signed_in.get("/api/cases/1").json()["steps"]
    assert signed_in.post("/api/cases/1/start").status_code == 202
    until(lambda: stopped(signed_in, 1) and len(signed_in.get("/api/cases/1").json()["steps"]) > len(steps))
    assert signed_in.get("/api/cases/1").json()["steps"][: len(steps)] == steps


def test_only_a_stopped_case_can_be_started_again(settings):
    with TestClient(create_app(settings, lambda case, store: "can't tell"), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        client.post("/api/cases", json=examples.ALARM)
        until(lambda: client.get("/api/cases/1").json()["case"]["state"] == "can't tell")
        answer = client.post("/api/cases/1/start")
        assert (answer.status_code, answer.json()) == (409, {"detail": "Only a stopped case can be started again"})


@pytest.mark.parametrize("address", ["/api/cases", "/api/cases/1/start"])
def test_starting_needs_the_passcode(client, address):
    answer = client.post(address, json=examples.ALARM)
    assert (answer.status_code, answer.json()) == (401, {"detail": "This needs the passcode"})
    assert client.get("/api/cases").json() == []


def test_an_unknown_case(signed_in):
    for answer in (signed_in.get("/api/cases/99"), signed_in.post("/api/cases/99/start")):
        assert (answer.status_code, answer.json()) == (404, {"detail": "There's no case 99"})


@pytest.mark.parametrize("body, reason", [
    (json.dumps({"incident": "INC-900", "alerts": [{k: v for k, v in examples.ALERT.items() if k != "service"}]}), "the service is missing"),
    ("{not json", "this isn't an alarm I can read"),
    ("[" * 100_000, "this isn't an alarm I can read"),
    (json.dumps("x" * 1_100_000), "this alarm is too long"),
])
def test_a_bad_alarm_is_sent_back_and_nothing_starts(signed_in, body, reason):
    answer = signed_in.post("/api/cases", content=body)
    assert answer.status_code == 422
    assert reason in answer.json()["detail"][0]
    assert signed_in.get("/api/cases").json() == []


def test_promise_8_no_answer_shows_an_email_or_card_digits(signed_in):
    signed_in.post("/api/cases", json=COMPLAINT)
    for address in ("/api/cases", "/api/cases/1", "/api/practice-alarms"):
        text = signed_in.get(address).text
        assert "[email]" in text and "maya.rios" not in text and "4417" not in text


def test_the_practice_alarms_can_be_sent_as_they_are(signed_in):
    alarms = signed_in.get("/api/practice-alarms").json()
    assert len(alarms) == 9
    for alarm in alarms:
        assert signed_in.post("/api/cases", json=alarm).status_code == 201
    # The original file and the copy with hidden data are the same alarm.
    assert signed_in.post("/api/cases", json=COMPLAINT).json()["new"] is False


def test_with_the_database_down_every_address_says_so(settings):
    broken = settings.model_copy(update={"database_url": type(settings.database_url)("postgresql://x@127.0.0.1:1/x")})
    with TestClient(create_app(broken, database_wait=0.3), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        for answer in (client.get("/api/cases"), client.get("/api/cases/1"), client.post("/api/cases", json=examples.ALARM)):
            assert (answer.status_code, answer.json()) == (503, {"detail": "The database doesn't answer."})
