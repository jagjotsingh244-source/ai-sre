import json
from pathlib import Path

import psycopg
import pytest

from aisre.foundation.forms import Alarm, Cause, Receipt, Report
from aisre.timeline.store import DatabaseDown, Store
from tests.step1 import examples

ALARM = Alarm.model_validate(examples.ALARM)
COMPLAINT = Alarm.model_validate_json(Path("environment/incidents/INC-013/alert.json").read_text())


@pytest.fixture
def store(database):
    with Store(database) as store:
        yield store


def test_after_a_restart_everything_is_still_there(database):
    receipt = Receipt.model_validate(examples.RECEIPT)
    cause = Cause.model_validate(examples.CAUSE)
    report = Report.model_validate(examples.REPORT)
    with Store(database) as store:
        case = store.add_case(ALARM)[0]
        step = store.add_step(case.number, "measure", seconds=0.4)
        store.add_step(case.number, "ask the AI", seconds=3, tokens=900, usd=0.02)
        store.add_receipt(receipt)
        store.add_cause(case.number, cause)
        store.add_report(case.number, report)
        store.set_state(case.number, "cause found")
    with Store(database) as store:
        saved = store.case(case.number)
        assert (saved.alarm, saved.state, saved.created_at) == (ALARM, "cause found", case.created_at)
        assert (saved.ai_calls, saved.seconds, saved.usd) == (1, 3.4, 0.02)
        assert store.cases() == [saved]
        assert store.steps(case.number)[0] == step
        assert [s.number for s in store.steps(case.number)] == [1, 2]
        assert store.receipts(case.number) == [receipt]
        assert store.causes(case.number) == [cause]
        assert store.reports(case.number) == [report]


@pytest.mark.parametrize("table", ["steps", "papers"])
@pytest.mark.parametrize("change", ["update {} set number = 9", "delete from {}", "truncate {}"])
def test_what_is_saved_cannot_be_changed_or_deleted(store, database, table, change):
    case = store.add_case(ALARM)[0]
    store.add_step(case.number, "measure", seconds=1)
    store.add_receipt(Receipt.model_validate(examples.RECEIPT))
    with psycopg.connect(database) as connection, pytest.raises(psycopg.Error, match="only be added"):
        connection.execute(change.format(table))
    assert len(store.steps(case.number)) == len(store.receipts(case.number)) == 1


def test_a_receipt_number_is_used_once_and_needs_its_case(store):
    receipt = Receipt.model_validate(examples.RECEIPT)
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        store.add_receipt(receipt)
    store.add_case(ALARM)[0]
    store.add_receipt(receipt)
    with pytest.raises(psycopg.errors.UniqueViolation):
        store.add_receipt(receipt)


def test_promise_8_no_email_and_no_card_digits_are_saved(store, database):
    case = store.add_case(COMPLAINT)[0]
    store.add_step(case.number, "call sam@mail.example", seconds=0)
    store.add_receipt(Receipt.model_validate(examples.RECEIPT | {"value": "email=sam@mail.example card=**** 4242"}))
    assert store.case(case.number).alarm.alerts[0].reporter == "[email]"
    assert "card ending [card]" in store.case(case.number).alarm.alerts[0].text
    with psycopg.connect(database) as connection:
        everything = str([connection.execute(f"select t::text from {t} t").fetchall() for t in ("cases", "steps", "papers")])
    assert "[email]" in everything
    for secret in ("maya.rios", "sam@mail", "4417", "4242"):
        assert secret not in everything


def test_an_unknown_case_is_none(store):
    assert store.case(99) is None


def test_it_connects_again_after_the_database_slept(store, database):
    case = store.add_case(ALARM)[0]
    with psycopg.connect(database, autocommit=True) as connection:
        connection.execute("select pg_terminate_backend(pid) from pg_stat_activity where pid <> pg_backend_pid() and datname = current_database()")
    assert store.case(case.number) == case


def test_a_database_that_is_down_gets_a_clear_message():
    with Store("postgresql://nobody@127.0.0.1:1/none", wait_seconds=0.5) as store:
        with pytest.raises(DatabaseDown, match="The database doesn't answer"):
            store.add_case(ALARM)[0]


def test_what_was_saved_on_day_one_still_opens():
    # Never edit these lines. If this fails, old cases can't be opened any more.
    old = json.loads(Path("tests/step1/saved_on_day_one.json").read_text())
    for form, saved in ((Alarm, "alarm"), (Receipt, "receipt"), (Cause, "cause"), (Report, "report")):
        form.model_validate(old[saved])


@pytest.mark.parametrize("start", ["card ending in 4417 ", "a@b.example " * 3, "a@b.c " * 100])
def test_a_text_that_grew_by_hiding_can_still_be_read(store, start):
    text = start + "x" * (5000 - len(start))
    full = Alarm.model_validate({"incident": "INC-900", "alerts": [examples.ALERT | {"text": text}]})
    case = store.add_case(full)[0]
    assert store.cases() == [case]
    assert store.add_case(full) == (case, False)
    store.add_cause(case.number, Cause.model_validate(examples.CAUSE | {"sentence": text}))
    assert "4417" not in str(store.causes(case.number))
