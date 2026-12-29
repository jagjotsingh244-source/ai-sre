"""One whole case while the AI is down: from the alarm to five saved receipts."""

import json
import re

import psycopg
import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.cases import work_on
from aisre.foundation.forms import Receipt, Step
from aisre.receipts import make
from aisre.timeline.store import Store
from tests.conftest import PASSCODE
from tests.step1 import examples
from tests.step1.test_worker import until
from tests.step2.practice import alarm, at


@pytest.fixture
def store(database):
    with Store(database) as store:
        yield store


def run(store, name="INC-010", settings=None):
    case, _ = store.add_case(alarm(name))
    if case.state == "stopped":
        assert store.start_again(case.number)
    store.set_state(case.number, work_on(store.take_next(), store, settings))
    return case.number


def test_a_case_saves_its_clock_its_steps_and_five_receipts(store, settings):
    number = run(store, settings=settings)
    case, steps, receipts = store.case(number), store.steps(number), store.receipts(number)
    assert (case.frozen_at, case.live_version[:8], case.state) == (at("2026-11-12 14:09"), "c6611ad5", "stopped")
    assert [step.kind for step in steps] == ["case opened"] + ["measured"] * 5 + ["judged", "no answer", "stopped"]
    assert "14:09" in steps[0].text and "c6611ad5" in steps[0].text
    assert [step.receipt for step in steps] == [None, 1, 2, 3, 4, 5, None, None, None]
    assert [(receipt.number, receipt.case, receipt.run) for receipt in receipts] == [(n, number, 1) for n in range(1, 6)]
    assert receipts[1].value == "978 of 2,418 requests failed"
    assert case.seconds > 0 and (case.ai_calls, case.usd) == (0, 0)


def test_a_saved_receipt_measures_the_same_again_and_a_changed_one_does_not(store, settings):
    from tests.step3.practice import receipts
    number = run(store, "INC-013", settings)
    desk = receipts("INC-013", case=number)
    for receipt in store.receipts(number):
        assert desk.again(receipt) == "same"
        assert desk.again(receipt.model_copy(update={"value": "3 of 4"})) == "different"


def test_started_again_it_only_measures_what_is_left(store, settings, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setitem(make.TOOLS, "group_logs", lambda *_, **__: 1 / 0)
        number = run(store, settings=settings)
    before = store.steps(number)
    assert [step.kind for step in before].count("measured") == 4
    assert [step.text for step in before if step.kind == "not checked"] == ["What do the errors say? Not checked: ZeroDivisionError"]
    assert run(store, settings=settings) == number
    after = store.steps(number)
    assert after[:len(before)] == before
    assert [step.kind for step in after[len(before):]] == ["started again", "measured", "judged", "no answer", "stopped"]
    assert [(receipt.number, receipt.run) for receipt in store.receipts(number)] == [(1, 1), (2, 1), (3, 1), (4, 1), (5, 2)]


def test_an_incident_without_records_says_so(signed_in):
    signed_in.post("/api/cases", json=examples.ALARM | {"incident": "INC-899"})
    until(lambda: signed_in.get("/api/cases/1").json()["case"]["state"] == "stopped")
    one = signed_in.get("/api/cases/1").json()
    assert one["receipts"] == [] and "There are no records for INC-899" in one["steps"][-1]["text"]


def test_the_live_server_measures(settings, passes):
    with TestClient(create_app(settings, passes=passes), base_url="https://testserver") as client:
        client.post("/api/passcode", content=PASSCODE)
        client.post("/api/cases", json=alarm("INC-010").model_dump(mode="json"))
        until(lambda: client.get("/api/cases/1").json()["case"]["state"] == "stopped", seconds=15)
        assert [one["number"] for one in client.get("/api/cases/1").json()["receipts"]] == [1, 2, 3, 4, 5]


def test_a_receipt_and_its_step_are_saved_together_or_not_at_all(store, database):
    store.add_case(alarm("INC-010"))
    receipt = Receipt.model_validate(examples.RECEIPT)
    store.add_measured(receipt, seconds=1)
    with pytest.raises(psycopg.errors.UniqueViolation):
        store.add_measured(receipt, seconds=1)
    assert len(store.steps(1)) == 1


def test_promise_8_nothing_personal_is_in_the_steps_or_receipts(store, database, settings):
    number = run(store, "INC-013", settings)
    store.add_step(number, "note", seconds=0, text="call sam@mail.example, card ending 4417")
    with psycopg.connect(database) as db:
        everything = str([db.execute(f"select t::text from {table} t").fetchall() for table in ("cases", "steps", "papers")])
    # As a number of its own: the digits can also be part of a time or a fingerprint
    assert "@" not in everything.replace("[email]", "") and not re.search(r"(?<![\w.])4417(?!\w)", everything)


def test_a_database_from_step_1_still_opens(database):
    with psycopg.connect(database) as db:  # the two tables as step 1 made them, with one old step
        db.execute("""create table cases (number bigint generated always as identity primary key, fingerprint text not null unique, alarm jsonb not null,
                      state text not null default 'waiting', created_at timestamptz not null default now(), frozen_at timestamptz, live_version text)""")
        db.execute("""create table steps (case_number bigint not null references cases, number int not null, kind text not null, at timestamptz not null default now(),
                      seconds double precision not null, tokens int not null, usd double precision not null, primary key (case_number, number))""")
        db.execute("insert into cases (fingerprint, alarm, state) values ('x', %s, 'stopped')", [json.dumps(examples.ALARM)])
        db.execute("insert into steps values (1, 1, 'case opened', now(), 0, 0, 0)")
    with Store(database) as store:
        assert [(step.kind, step.text, step.receipt) for step in store.steps(1)] == [("case opened", None, None)]
        store.add_step(1, "started again", seconds=0, text="Going on")
        assert store.steps(1)[1].text == "Going on"
    Step.model_validate(examples.STEP)
