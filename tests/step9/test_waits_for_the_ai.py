"""Still down after 3 tries? Then the case itself waits 1, 3 and 10 minutes, with one try each time, and goes on by itself. The clock is a fake one."""

from datetime import UTC, datetime, timedelta

import pytest

from aisre.foundation.app import create_app
from aisre.gateway import door
from aisre.gateway.door import NoAnswer
from aisre.proof.fake_ai import FakeAI, down
from aisre.proof.run_all import said_once
from aisre.foundation.cases import used, work_on
from tests.conftest import PASSCODE
from tests.step1.test_worker import until
from tests.step2.practice import alarm

WAITING = "waiting for the AI"
HANGS = NoAnswer("no answer in time", may_cost=True)


@pytest.fixture
def patient(settings):
    return settings.model_copy(update={"ai_waits_minutes": (1, 3, 10), "ai_waits_seconds": (0, 0)})


def turn(store, settings, ai, later=0):
    """Whoever takes the next case so many minutes from now. None if nobody is due."""
    case = store.take_next(datetime.now(UTC) + timedelta(minutes=later))
    if case is None:
        return None
    return work_on(case, store, settings, ai)


def test_back_after_two_minutes_and_it_goes_on_without_a_click(store, patient):
    store.add_case(alarm("INC-010"))
    ai = FakeAI([*[down()] * 4, *said_once("INC-010")])
    assert turn(store, patient, ai) == WAITING and len(ai.questions) == 3
    assert turn(store, patient, ai) is None  # nobody asks before its time
    assert turn(store, patient, ai, later=1.1) == WAITING and len(ai.questions) == 4  # one try only
    assert turn(store, patient, ai, later=2) is None
    assert turn(store, patient, ai, later=3.1) == "cause found"
    kinds = [step.kind for step in store.steps(1)]
    assert kinds.count(WAITING) == 2 and "started again" not in kinds and "went on" not in kinds
    assert "again by itself in 1 minute, then after 3 and 10 more" in next(step.text for step in store.steps(1) if step.kind == WAITING)


def test_never_back_is_six_tries_in_all_and_then_try_again_still_works(store, patient):
    store.add_case(alarm("INC-010"))
    ai = FakeAI([down()] * 20)
    states = [turn(store, patient, ai, later) for later in (0, 1.1, 3.1, 10.1)]
    assert states == [WAITING] * 3 + ["stopped"] and len(ai.questions) == 6
    assert "didn't answer 6 times" in store.steps(1)[-1].text and "1, 3 and 10 minutes" in store.steps(1)[-1].text
    store.set_state(1, "stopped")
    assert store.start_again(1) and turn(store, patient, FakeAI(said_once("INC-010"))) == "cause found"


def test_after_an_answer_the_door_has_its_three_tries_again(store, patient):
    store.add_case(alarm("INC-010"))
    first, *rest = said_once("INC-010")
    ai = FakeAI([*[down()] * 3, first, *[down()] * 2, *rest])
    assert [turn(store, patient, ai), turn(store, patient, ai, 1.1)] == [WAITING, "cause found"]


def test_the_waiting_is_not_part_of_the_three_minutes(store, patient):
    store.add_case(alarm("INC-010"))
    turn(store, patient, FakeAI([down()] * 3))
    steps = store.steps(1)
    awake = steps[-1].model_copy(update={"kind": "no answer", "at": steps[-1].at + timedelta(minutes=14)})
    assert steps[-1].kind == WAITING and used([*steps, awake]) == pytest.approx(used(steps)) and used(steps) < 30


def test_a_call_that_hangs_is_not_repeated_at_once_so_there_is_money_for_the_judge(store, patient):
    store.add_case(alarm("INC-010"))
    ai = FakeAI([HANGS, *said_once("INC-010")])
    assert turn(store, patient, ai) == WAITING and len(ai.questions) == 1
    assert store.case(1).usd > 0.05  # the most it could cost
    assert turn(store, patient, ai, 1.1) == "cause found" and store.case(1).usd <= patient.usd_per_case


def test_nobody_signed_in_is_nothing_to_wait_for(store, patient):
    store.add_case(alarm("INC-010"))
    ai = FakeAI([down(403)])
    assert turn(store, patient, ai) == "stopped" and len(ai.questions) == 1


def test_a_waiting_case_leaves_its_place_and_the_server_wakes_it_up(settings):
    """The whole server, with pauses of a second. The second case doesn't have to wait for the first one."""
    from fastapi.testclient import TestClient
    quick = settings.model_copy(update={"ai_waits_minutes": (0.02,), "ai_waits_seconds": (0, 0), "cases_at_once": 1})
    ai = FakeAI([*[down()] * 3, *said_once("INC-010")])
    with TestClient(create_app(quick, send=ai), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        client.post("/api/cases", json=alarm("INC-010").model_dump(mode="json"))
        until(lambda: client.get("/api/cases/1").json()["case"]["state"] == "cause found", seconds=20)
        kinds = [step["kind"] for step in client.get("/api/cases/1").json()["steps"]]
    assert kinds.count(WAITING) == 1


def test_only_one_part_asks_again():
    """The door has the only loop around a question, and Temporal's own tries only start a piece again that nobody works on any more."""
    from pathlib import Path
    asks = [file.name for file in Path("aisre").rglob("*.py") if "_in_time(self._send" in file.read_text()]
    assert asks == ["door.py"] and door.TURN
