"""Every receipt opens its real lines, and can be measured again."""

import re

import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.receipts import make
from tests.conftest import PASSCODE  # noqa: F401
from tests.step5.practice import run, verdict


@pytest.fixture
def page(store, settings):
    """A finished case, seen by a visitor without the passcode."""
    run(store, settings, verdict())
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        yield client


def test_every_receipt_opens_and_gives_the_same_number_again(page):
    case = page.get("/api/cases/1").json()
    assert len(case["receipts"]) == 6 and case["reports"] and case["causes"]
    for receipt in case["receipts"]:
        opened = page.get(f"/api/cases/1/receipts/{receipt['number']}").json()
        assert [one["line"] for one in opened["lines"] if one["line"] != 1 or receipt["file"] != "metrics.csv"] == receipt["lines"]
        again = page.post(f"/api/cases/1/receipts/{receipt['number']}/again").json()
        assert again == {"result": "same", "value": receipt["value"]}


def test_the_lines_are_the_real_ones(page):
    lines = page.get("/api/cases/1/receipts/2").json()["lines"]
    with open("environment/incidents/INC-010/metrics.csv") as file:
        real = file.read().splitlines()
    assert lines[0]["text"] == real[0] and lines[1] == {"line": 235, "text": real[234]}


def test_a_different_number_is_shown_next_to_the_old_one(page, monkeypatch):
    real = make.TOOLS["read_number"]
    monkeypatch.setitem(make.TOOLS, "read_number", lambda *a, **k: real(*a, **k)._replace(value="900 of 2,418 requests failed"))
    assert page.post("/api/cases/1/receipts/2/again").json() == {"result": "different", "value": "900 of 2,418 requests failed"}


def test_when_it_cannot_be_measured_any_more_it_says_so(page, monkeypatch):
    def gone(*_, **__):
        raise OSError("sam@mail.example")
    monkeypatch.setitem(make.TOOLS, "read_number", gone)
    assert page.post("/api/cases/1/receipts/2/again").json() == {"result": "gone", "value": None}


@pytest.mark.parametrize("number", ["99", "0", "x"])
def test_a_receipt_that_does_not_exist(page, number):
    assert page.get(f"/api/cases/1/receipts/{number}").status_code in (404, 422)
    assert page.post(f"/api/cases/1/receipts/{number}/again").status_code in (404, 422)


def test_even_the_real_line_has_its_personal_data_hidden(store, settings):
    run(store, settings, verdict(causes=[]), name="INC-013")
    with TestClient(create_app(settings), base_url="https://testserver") as client:
        shown = "".join(client.get(f"/api/cases/1/receipts/{one.number}").text for one in store.receipts(1))
    assert not re.search(r"[\w.]+@[\w-]+\.\w", shown) and not re.search(r"ending (in )?\d{4}", shown)
