"""A new model or prompt goes live only after the locked set."""

import uuid

import psycopg
import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.forms import Cause
from aisre.investigate import desk
from aisre.proof import locked_set, run_all
from aisre.proof.fake_ai import FakeAI
from aisre.proof.fingerprint import NOT_PASSED, why_not
from aisre.timeline.store import Store
from tests.conftest import PASSCODE
from tests.step1.test_worker import until
from tests.step2.practice import alarm
from tests.step13.conftest import store  # noqa: F401


def good_one(incident):
    return FakeAI(run_all.said_once(incident))


@pytest.fixture
def another_store(postgres):
    name = "t" + uuid.uuid4().hex
    with psycopg.connect(postgres.format("postgres"), autocommit=True) as connection:
        connection.execute(f"create database {name}")
    with Store(postgres.format(name)) as fresh:
        yield fresh


def blames_the_newest_version(case, store, settings, send):
    """How a case with a bad prompt could end, if the checks missed it too. The locked set has to catch it alone."""
    store.add_cause(case.number, Cause(sentence="The newest version broke it", family="code regression", change="f9aa74f3024d", receipts_for=[1], receipts_against=[],
                                       certainty="proven", link_only_in_code=None))
    store.add_step(case.number, "report ready", 0, text="Report ready")
    return "cause found"


def test_a_worse_prompt_is_refused_at_the_first_wrong_blame_and_a_good_one_gets_through(store, another_store, settings, tmp_path, monkeypatch):  # noqa: F811
    file = tmp_path / "tries.jsonl"
    assert locked_set.run(store, settings, good_one, file)["passed"] and why_not(settings, file) is None

    monkeypatch.setattr(desk, "INSTRUCTIONS", desk.INSTRUCTIONS + "\n- The newest version is always to blame.")
    assert why_not(settings, file) == NOT_PASSED
    monkeypatch.setattr(locked_set, "work_on", blames_the_newest_version)
    said = locked_set.run(another_store, settings, good_one, file)
    assert not said["passed"] and said["why"].startswith("Refused at INC-004") and [one["incident"] for one in said["answers"]] == ["INC-004"]
    assert why_not(settings, file) == NOT_PASSED


@pytest.fixture
def the_real_ai(monkeypatch):
    """Not really: it plays back what the real one said, at the place where the real one is asked."""
    asked, ai = [], good_one("INC-010")

    def real(question, seconds):
        asked.append(question)
        return ai(question, seconds)
    monkeypatch.setattr("aisre.foundation.cases.gemini", lambda settings: real)
    return asked


def test_the_app_starts_no_case_until_its_version_has_passed(store, settings, tmp_path, the_real_ai):  # noqa: F811
    file = tmp_path / "tries.jsonl"

    def ends(page, number):
        until(lambda: page.get(f"/api/cases/{number}").json()["case"]["state"] not in ("waiting", "working"), 30)
        return page.get(f"/api/cases/{number}").json()

    with TestClient(create_app(settings, passes=file), base_url="https://testserver") as page:
        page.post("/api/passcode", content=PASSCODE)
        number = page.post("/api/cases", content=alarm("INC-010").model_dump_json(by_alias=True)).json()["number"]
        body = ends(page, number)
        assert body["case"]["state"] == "stopped" and body["steps"][-1]["text"] == NOT_PASSED and not body["receipts"] and not the_real_ai
        assert page.get("/api/cases/INC-010").json()["reports"]  # the saved ones still open

    assert locked_set.run(store, settings, good_one, file)["passed"]
    with TestClient(create_app(settings, passes=file), base_url="https://testserver") as page:
        page.post("/api/passcode", content=PASSCODE)
        assert page.post(f"/api/cases/{number}/start").status_code == 202
        assert ends(page, number)["case"]["state"] == "cause found" and the_real_ai
