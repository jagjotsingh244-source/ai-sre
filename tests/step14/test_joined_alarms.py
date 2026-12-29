"""The page lists each joined alarm with the reason, and says which came later. One click gives an alarm its own case."""

import json
import threading

import pytest
from fastapi.testclient import TestClient

from aisre.dashboard import terminal
from aisre.foundation.app import create_app
from aisre.intake.storm import MIND, why_together
from tests.conftest import PASSCODE
from tests.step1 import examples
from tests.step1.test_worker import until
from tests.step14.practice import made_up, one_by_one
from tests.step8.test_same_in_the_terminal import serving


@pytest.fixture
def busy(settings):
    """A server whose first two cases take as long as the test wants. The others wait."""
    go_on = threading.Event()

    def work(case, store):
        store.set_clock(case.number, case.created_at, None)
        go_on.wait(20)
        return "cause found"

    with TestClient(create_app(settings, work), base_url="https://testserver") as page:
        page.post("/api/passcode", content=PASSCODE)
        page.go_on = go_on
        yield page
        go_on.set()


def send(page, *alarms):
    return [page.post("/api/cases", json=one.model_dump(mode="json")) for one in alarms]


def state(page, number):
    return page.get(f"/api/cases/{number}").json()["case"]["state"]


def started(page, number):
    return page.get(f"/api/cases/{number}").json()["case"]["frozen_at"] is not None


def test_the_reason_on_the_page_is_the_rule_that_joined_it(busy):
    first, joined = send(busy, made_up("payment"), made_up("checkout", 60))
    assert (first.status_code, first.json()) == (201, {"number": 1, "new": True})
    why = why_together(made_up("checkout", 60).alerts[0], made_up("payment").alerts).text
    assert joined.status_code == 200 and joined.json()["number"] == 1 and not joined.json()["new"] and joined.json()["joined"]["why"] == why
    shown = busy.get("/api/cases/1/alarms").json()["alarms"]
    assert shown == busy.get("/api/cases/1").json()["alarms"]
    assert shown["title"] == "2 alarms, one case" and shown["mind"] == f"{MIND}."
    opened, second = shown["alarms"]
    assert opened["why"] == "The first one. It opened the case." and opened["number"] is None
    assert second["why"].startswith(f"{why}.") and second["alarm"] == "checkout, P1: 5xx error rate above 5%" and second["number"]


def test_one_that_came_later_says_so_and_starts_nothing(busy):
    send(busy, made_up("payment"))
    until(lambda: started(busy, 1))
    [late] = send(busy, made_up("checkout"))
    assert late.json()["joined"]["late"] is True
    row = busy.get("/api/cases/1/alarms").json()["alarms"]["alarms"][1]
    assert row["late"] and "came later" in row["why"] and "nobody looked at it" in row["why"]
    busy.go_on.set()
    until(lambda: state(busy, 1) == "cause found")
    send(busy, made_up("checkout", symptom="too slow"))
    assert state(busy, 1) == "cause found" and busy.get("/api/cases/1").json()["case"]["usd"] == 0 and len(busy.get("/api/cases").json()) == 1


def test_a_case_without_joined_alarms_lists_nothing(busy):
    send(busy, made_up("payment"))
    assert busy.get("/api/cases/1/alarms").json() == {"alarms": None}
    assert busy.get("/api/cases/INC-008/alarms").json() == {"alarms": None}


def test_one_click_gives_an_alarm_its_own_case(busy):
    send(busy, made_up("payment"))
    until(lambda: started(busy, 1))
    send(busy, made_up("checkout"))
    number = busy.get("/api/cases/1/alarms").json()["alarms"]["alarms"][1]["number"]
    click = busy.post(f"/api/cases/1/alarms/{number}/own")
    assert (click.status_code, click.json()) == (201, {"number": 2})
    until(lambda: started(busy, 2))  # it begins by itself
    services = lambda case: [one["service"] for one in busy.get(f"/api/cases/{case}").json()["case"]["alarm"]["alerts"]]
    assert services(1) == ["payment"] and services(2) == ["checkout"]
    assert busy.get("/api/cases/1/alarms").json() == {"alarms": None}
    again = busy.post(f"/api/cases/1/alarms/{number}/own")
    assert (again.status_code, again.json()) == (409, {"detail": "This alarm isn't in this case any more"})


def test_the_click_needs_the_passcode(busy):
    send(busy, made_up("payment"), made_up("checkout"))
    number = busy.get("/api/cases/1/alarms").json()["alarms"]["alarms"][1]["number"]
    busy.cookies.clear()
    assert busy.post(f"/api/cases/1/alarms/{number}/own").status_code == 401 and len(busy.get("/api/cases").json()) == 1


def test_a_saved_case_can_not_be_split(busy):
    assert busy.post("/api/cases/INC-008/alarms/1/own").status_code == 404


def test_the_words_when_an_answer_had_looked_at_it(store):
    from aisre.intake.storm import in_words
    from tests.step14.practice import take
    take(store, made_up("payment"))
    take(store, made_up("checkout"))
    store.take_next()
    store.set_state(1, "cause found")
    store.own_case(1, store.joined(1)[0].number)
    shown = in_words(store.case(1), store.joined(1))
    assert shown["title"] == "1 alarm, one case" and shown["alarms"][1]["number"] is None and "its own case: 2" in shown["alarms"][1]["why"]


# The terminal

def test_the_terminal_sends_a_storm_one_by_one(settings, monkeypatch, capsys):
    monkeypatch.setattr(terminal, "load_settings", lambda: settings)
    with serving(create_app(settings, lambda case, store: "can't tell")) as link:
        assert terminal.main(["send", "environment/incidents/INC-008/alert.json", "--one-by-one", "--at", link]) == 0
        said = capsys.readouterr().out
        assert said.count("is open.") == 3 and "20 alarms, 3 cases" in said
        assert said.count("belongs to case") == 17 and "The same part" in said and "needs postgres" in said
        assert len(one_by_one("INC-008")) == 20


def test_the_terminal_says_where_a_joined_alarm_went(settings, monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(terminal, "load_settings", lambda: settings)
    files = []
    for service in ("payment", "checkout"):
        files.append(tmp_path / f"{service}.json")
        files[-1].write_text(json.dumps({**examples.ALARM, "alerts": [examples.ALERT | {"service": service}]}))
    with serving(create_app(settings, lambda case, store: "can't tell")) as link:
        assert [terminal.main(["send", str(file), "--at", link]) for file in files] == [0, 0]
    assert "It belongs to case 1: Checkout needs payment, and both began at 10:00." in capsys.readouterr().out


def test_the_head_of_a_case_shows_its_most_urgent_alarm(client):
    """One that joined can be more urgent than the first one."""
    body = client.get("/api/cases/INC-008").json()
    assert [one["severity"] for one in body["case"]["alarm"]["alerts"]][0] == "P3"
    assert terminal.answer_lines(body)[0].split()[1] == "P1"


def test_the_terminal_lists_them_too():
    shown = {"title": "2 alarms, one case", "alarms": [{"alarm": "payment, P1: down", "rang": "10:00", "why": "The first one."}, {"alarm": "checkout, P1: down", "rang": "10:01", "why": "Checkout needs payment."}], "mind": "Mind."}
    assert terminal.alarm_lines(shown) == ["2 alarms, one case", "- 10:00 payment, P1: down", "  The first one.", "- 10:01 checkout, P1: down", "  Checkout needs payment.", "Mind.", ""]
    assert terminal.alarm_lines(None) == []
