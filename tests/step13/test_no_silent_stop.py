"""No silent stop: a case that stops always says why, and never shows the fault's own text. A model without a price is refused at the start."""

import psycopg
import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.settings import SettingsProblem, load_settings
from aisre.investigate import first_look
from aisre.receipts.make import Receipts
from aisre.timeline.store import Store
from tests.step1.test_settings import only_test_keys  # noqa: F401
from tests.step1.test_worker import until
from tests.step2.practice import alarm

SECRET = "sam.example@pinecart.example"


def stopped(app, database, prepare=lambda number: None):
    with Store(database) as store:
        number = store.add_case(alarm("INC-010"))[0].number
        prepare(number)
        with TestClient(app, base_url="https://testserver"):
            until(lambda: store.case(number).state == "stopped", 20)
        return store.steps(number)[-1]


def test_a_fault_nobody_thought_of_names_its_kind_and_nothing_else(settings, database):
    def work(case, store):
        raise KeyError(SECRET)
    last = stopped(create_app(settings, work), database)
    assert last.kind == "stopped" and "fault in our own code" in last.text and "KeyError" in last.text and "saved" in last.text
    assert SECRET not in last.text and "[email]" not in last.text


def test_a_case_that_breaks_in_the_middle_keeps_what_it_measured(settings, database, monkeypatch, passes):
    monkeypatch.setattr("aisre.foundation.cases.Investigation.next", lambda self: 1 / 0)
    last = stopped(create_app(settings, passes=passes), database)
    assert "ZeroDivisionError" in last.text and last.number > 5


def test_a_tool_that_breaks_in_a_new_way_is_only_not_checked(settings, database, monkeypatch, passes):
    def breaks(*_, **__):
        raise RecursionError(SECRET)
    monkeypatch.setattr(Receipts, "measure", breaks)
    last = stopped(create_app(settings, passes=passes), database)
    assert last.text and SECRET not in last.text and first_look


def test_a_case_that_the_server_left_behind_says_so(settings, database):
    def left_behind(number):
        with psycopg.connect(database) as db:
            db.execute("update cases set state = 'working' where number = %s", [number])
    last = stopped(create_app(settings, lambda case, store: "can't tell"), database, left_behind)
    assert last.kind == "stopped" and "server went down" in last.text


def test_a_case_that_cannot_be_read_says_so(settings, database):
    def broken(number):
        with psycopg.connect(database) as db:
            db.execute("update cases set alarm = alarm || '{\"incident\": \"nonsense\"}' where number = %s", [number])
    with Store(database) as store:
        number = store.add_case(alarm("INC-010"))[0].number
        broken(number)
        with pytest.raises(ValueError):
            store.take_next()
        assert "can't be read" in store.steps(number)[-1].text


@pytest.mark.parametrize("name, value", [("AI_MODEL", "gemini-9-nova"), ("AI_MODELS", '{"judge": "gemini-9-nova"}')])
def test_a_model_without_a_price_stops_the_app_at_the_start(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(SettingsProblem) as problem:
        load_settings(env_file=None)
    assert "no price for gemini-9-nova" in str(problem.value)


def test_a_model_with_a_price_starts(monkeypatch):
    monkeypatch.setenv("AI_MODEL", "gemini-3.5-flash-lite")
    assert load_settings(env_file=None).ai_model == "gemini-3.5-flash-lite"
