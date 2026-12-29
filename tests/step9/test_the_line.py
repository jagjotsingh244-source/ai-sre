"""The waiting line: at most 2 cases at once, the most urgent first. And both share one door to the AI."""

import threading
import time

import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.forms import Alarm
from aisre.gateway.door import Door, LimitReached
from aisre.proof.fake_ai import FakeAI, good, slow
from tests.conftest import PASSCODE
from tests.step1 import examples
from tests.step1.test_worker import SlowWork, until
from tests.step2.practice import alarm
from tests.step4.practice import Small


def one(number, severity="P4"):  # each with records of its own, or they would join one case
    return Alarm.model_validate({"incident": f"INC-{900 + number}", "alerts": [examples.ALERT | {"symptom": f"Trouble number {number}", "severity": severity}]})


def test_of_twenty_alarms_the_p1_starts_before_every_waiting_p4(store):
    for number in range(1, 20):
        store.add_case(one(number))
    store.add_case(one(20, "P1"))
    assert [store.take_next().number for _ in range(20)] == [20, *range(1, 20)]


def test_the_worst_alert_of_a_storm_decides(store):
    store.add_case(one(1, "P3"))
    both = one(2, "P4")
    store.add_case(both.model_copy(update={"alerts": [*both.alerts, one(3, "P2").alerts[0]]}))
    assert store.take_next().number == 2


def test_two_workers_never_get_the_same_case(store):
    for number in range(30):
        store.add_case(one(number))
    taken, lock = [], threading.Lock()

    def take():
        while case := store.take_next():
            with lock:
                taken.append(case.number)
    many = [threading.Thread(target=take) for _ in range(6)]
    [each.start() for each in many]
    [each.join() for each in many]
    assert sorted(taken) == list(range(1, 31))


def test_two_run_and_the_third_waits_but_its_number_comes_at_once(settings):
    work = SlowWork()
    with TestClient(create_app(settings, work), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        states = lambda: [case["state"] for case in client.get("/api/cases").json()][::-1]
        for number in (1, 2):
            client.post("/api/cases", json=one(number).model_dump(mode="json"))
        until(lambda: states() == ["working", "working"])
        began = time.monotonic()
        assert client.post("/api/cases", json=one(3).model_dump(mode="json")).json()["number"] == 3 and time.monotonic() - began < 1
        time.sleep(0.2)
        assert states() == ["working", "working", "waiting"]
        work.go_on.set()
        until(lambda: states() == ["can't tell"] * 3)
    assert work.most == 2


def test_a_stuck_case_does_not_stop_the_next_ones(settings):
    let_go = threading.Event()

    def work(case, store):
        if case.number == 1:
            let_go.wait(20)
        return "can't tell"
    with TestClient(create_app(settings, work), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        for number in range(1, 5):
            client.post("/api/cases", json=one(number).model_dump(mode="json"))
        until(lambda: [case["state"] for case in client.get("/api/cases").json()] == ["can't tell"] * 3 + ["working"])
        let_go.set()


# Not too fast: two cases share one door

class Watches(FakeAI):
    out = most = 0

    def __call__(self, question, seconds):
        self.out += 1
        self.most = max(self.most, self.out)
        try:
            return super().__call__(question, seconds)
        finally:
            self.out -= 1


def test_two_cases_ask_at_the_same_moment_and_one_waits_for_its_turn(store, settings):
    for name in ("INC-010", "INC-004"):
        store.add_case(alarm(name))
    ai = Watches([slow(0.4, good({"word": "a"}))] * 6)
    ask = lambda case: [Door(case, store, settings, ai).ask("investigate", "Answer.", "What?", Small, lambda form: form.word, 60) for _ in range(3)]
    both = [threading.Thread(target=ask, args=(case,)) for case in (1, 2)]
    [each.start() for each in both]
    [each.join() for each in both]
    assert ai.most == 1 and len(ai.questions) == 6  # no question got lost
    assert [len(store.steps(case)) for case in (1, 2)] == [3, 3]
    assert max(step.seconds for case in (1, 2) for step in store.steps(case)) > 0.7  # the waiting stands in its seconds


def test_waiting_for_the_turn_uses_up_the_time(store, settings):
    for name in ("INC-010", "INC-004"):
        store.add_case(alarm(name))
    ai = FakeAI([slow(2, good({"word": "a"}))] * 2)
    first = threading.Thread(target=lambda: Door(1, store, settings, ai).ask("investigate", "Answer.", "What?", Small, lambda form: form.word, 60))
    first.start()
    until(lambda: ai.questions)
    with pytest.raises(LimitReached, match="time"):
        Door(2, store, settings, ai).ask("investigate", "Answer.", "What?", Small, lambda form: form.word, 0.3)
    first.join()
    assert len(ai.questions) == 1
