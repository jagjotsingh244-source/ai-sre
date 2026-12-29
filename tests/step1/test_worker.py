import threading
import time

import psycopg
import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.forms import Alarm
from aisre.intake import worker
from aisre.timeline.store import Store
from tests.conftest import PASSCODE
from tests.step1 import examples


def alarm(service="checkout"):
    return {"incident": "INC-900", "alerts": [examples.ALERT | {"service": service}]}


def until(check, seconds=5):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "it took too long"
        time.sleep(0.02)


class SlowWork:
    """Works on a case until the test lets go of it."""

    def __init__(self):
        self.go_on, self.running, self.most = threading.Event(), 0, 0

    def __call__(self, case, store):
        self.running += 1
        self.most = max(self.most, self.running)
        self.go_on.wait(10)
        self.running -= 1
        return "can't tell"


@pytest.fixture
def work():
    work = SlowWork()
    yield work
    work.go_on.set()


@pytest.fixture
def client(settings, work):
    one_place = settings.model_copy(update={"cases_at_once": 1})  # two of them have their tests in step 9
    with TestClient(create_app(one_place, work), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        yield client


def states(client):
    return {case["number"]: case["state"] for case in client.get("/api/cases").json()}


def test_the_number_comes_at_once_and_the_second_case_waits(client, work):
    first = client.post("/api/cases", json=alarm()).json()["number"]
    until(lambda: states(client)[first] == "working")
    before = time.monotonic()
    second = client.post("/api/cases", json=alarm("notifications")).json()["number"]  # Cart would join: Checkout needs it
    assert time.monotonic() - before < 1
    time.sleep(0.2)
    assert states(client) == {first: "working", second: "waiting"}
    work.go_on.set()
    until(lambda: states(client) == {first: "can't tell", second: "can't tell"})
    assert work.most == 1


def test_the_same_alarm_while_it_runs_starts_nothing_new(client, work):
    number = client.post("/api/cases", json=alarm()).json()["number"]
    until(lambda: states(client)[number] == "working")
    assert client.post("/api/cases", json=alarm()).json() == {"number": number, "new": False}
    assert states(client) == {number: "working"}


def test_work_that_breaks_stops_its_case_but_not_the_next(settings):
    def work(case, store):
        if case.alarm.alerts[0].service == "checkout":
            raise RuntimeError("broken")
        return "can't tell"

    with TestClient(create_app(settings, work), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        for service in ("checkout", "notifications"):
            client.post("/api/cases", json=alarm(service))
        until(lambda: set(states(client).values()) == {"stopped", "can't tell"})


def test_after_a_restart_no_case_works_forever_and_waiting_ones_go_on(settings, database, work):
    with Store(database) as store:
        cut_off = store.add_case(Alarm.model_validate(alarm()))[0].number
        store.set_state(cut_off, "working")
        waiting = store.add_case(Alarm.model_validate(alarm("cart")))[0].number
    work.go_on.set()
    with TestClient(create_app(settings, work), base_url="https://testserver") as client:
        until(lambda: states(client) == {cut_off: "stopped", waiting: "can't tell"})


def test_a_case_that_cannot_be_read_does_not_stop_the_others(settings, database, monkeypatch):
    monkeypatch.setattr(worker, "RETRY_SECONDS", 0.05)
    with Store(database) as store:
        broken = store.add_case(Alarm.model_validate(alarm()))[0].number
        good = store.add_case(Alarm.model_validate(alarm("cart")))[0].number
        with psycopg.connect(database) as db:
            db.execute("update cases set alarm = '{}' where number = %s", [broken])
        with TestClient(create_app(settings, lambda case, store: "can't tell"), base_url="https://testserver"):
            until(lambda: store.case(good).state == "can't tell")
    with psycopg.connect(database) as db:
        assert db.execute("select state from cases where number = %s", [broken]).fetchone() == ("stopped",)
