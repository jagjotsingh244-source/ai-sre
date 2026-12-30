"""Was it right? Only the owner's answer about a finished case makes it remember anything."""

import json
from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from aisre.foundation.refused import Refused
from aisre.memory.right import say, status
from aisre.proof.practice import INCIDENTS, LOCKED
from tests.step2.practice import alarm
from tests.step13.past import put

LATER = datetime(2099, 1, 1, tzinfo=UTC)


def past(store, before=LATER):
    return store.past_cases(before)


def test_without_an_answer_nothing_is_remembered(store):
    put(store, "INC-902")
    assert past(store) == []


def test_after_right_it_remembers_what_the_receipts_say(store):
    number = put(store, "INC-901")
    say(store, number, True)
    [one] = past(store)
    assert (one.case, one.part, one.family) == (number, "payment", "config regression") and one.cause == store.causes(number)[0].sentence
    assert one.errors == {"card processor request timed out after # ms (attempt #/#)": 304}
    assert one.tests == ["read_number: p50_ms of payment", "read_change: what the newest change touched"]


def test_wrong_needs_the_real_cause_and_remembers_that_one(store):
    number = put(store, "INC-901")
    with pytest.raises(Refused, match="real cause"):
        say(store, number, False, "  ")
    say(store, number, False, "The card company was slow. Ask sam@pinecart.example")
    [one] = past(store)
    assert one.cause == "The card company was slow. Ask [email]" and one.family is None and one.tests == []


def test_the_newest_answer_counts_and_the_older_ones_stay(store, database):
    number = put(store, "INC-901")
    say(store, number, True)
    say(store, number, False, "Something else")
    assert [one.cause for one in past(store)] == ["Something else"] and [one.right for one in store.answers_about(number)] == [True, False]
    with psycopg.connect(database) as db, pytest.raises(psycopg.errors.RaiseException):
        db.execute("delete from memory")


def test_an_answer_that_was_changed_after_the_alarm_does_not_bring_the_old_one_back(store):
    number = put(store, "INC-901")
    say(store, number, True, clock=lambda: LATER - timedelta(days=3))
    assert len(past(store, LATER - timedelta(days=2))) == 1
    say(store, number, False, "Something else", clock=lambda: LATER - timedelta(days=1))
    assert past(store, LATER - timedelta(days=2)) == []


@pytest.mark.parametrize("state", ["waiting", "working", "stopped", "waiting for the AI"])
def test_only_a_finished_case_can_be_judged(store, state):
    number = put(store, "INC-901")
    store.set_state(number, state)
    with pytest.raises(Refused, match="finished"):
        say(store, number, True)


@pytest.mark.parametrize("name", LOCKED)
def test_a_locked_incident_teaches_nothing(store, name):
    with pytest.raises(Refused, match="locked"):
        say(store, put(store, name), True)
    assert past(store) == [] and set(LOCKED) < set(INCIDENTS)


def test_an_incident_that_may_be_from_the_exam_teaches_nothing(store):
    """No name of the exam stands here. Whatever isn't a practice incident could be one."""
    case, _ = store.add_case(alarm("INC-010").model_copy(update={"incident": "INC-899"}))
    store.set_state(case.number, "cause found")
    with pytest.raises(Refused, match="exam"):
        say(store, case.number, True)


def test_right_about_a_cant_tell_has_no_cause_to_remember(store):
    number = put(store, "INC-901", state="can't tell")
    say(store, number, True)
    assert past(store) == [] and "Nothing" in status(store, store.case(number))["remembers"][0]


def test_no_personal_data_is_remembered(store, database):
    say(store, put(store, "INC-901"), False, "Card 4111 1111 1111 1111 of sam@pinecart.example")
    with psycopg.connect(database) as db:
        text = json.dumps(db.execute("select form, past from memory").fetchall())
    assert "4111" not in text and "sam@" not in text


def test_what_the_page_shows(store):
    number = put(store, "INC-901")
    now = status(store, store.case(number))
    assert now == {"ask": True, "why_not": None, "said": None, "cause": None, "remembers": []}
    say(store, number, True)
    now = status(store, store.case(number))
    assert now["said"] == "right" and any("payment broke first" in one for one in now["remembers"]) and "read_number" not in str(now)
    locked = status(store, store.case(put(store, "INC-004")))
    assert not locked["ask"] and "locked" in locked["why_not"]


def test_only_the_owner_can_answer_and_everybody_can_read(store, request):
    from tests.conftest import PASSCODE
    number = put(store, "INC-901")  # before the app starts. Else its worker could take the case while it's only half written
    client = request.getfixturevalue("client")
    send = lambda **said: client.post(f"/api/cases/{number}/right", json=said)
    assert send(right=True).status_code == 401 and past(store) == []
    assert client.get(f"/api/cases/{number}").json()["memory"]["ask"]
    client.post("/api/passcode", content=PASSCODE)
    assert send(right=False).status_code == 409 and send(right="maybe").status_code == 422
    assert send(right=True).status_code == 200 and len(past(store)) == 1
    assert client.post("/api/cases/INC-010/right", json={"right": True}).status_code == 404
    assert "memory" not in client.get("/api/cases/INC-010").json()
