"""A saved case plays from its saved steps, a bit faster than it ran. It never asks the AI and starts nothing."""

import asyncio
import json

import pytest

from aisre.foundation.privacy import hide
from aisre.proof.practice import INCIDENTS
from aisre.timeline import live
from aisre.timeline.saved import Saved
from tests.step5.practice import run, verdict

ALL = list(INCIDENTS)


@pytest.fixture
def quick(monkeypatch):
    monkeypatch.setattr(live, "SHORTEST", 0)
    monkeypatch.setattr(live, "LONGEST", 0)


def events(client, address):
    """(name, data) of everything the page gets."""
    text = client.get(address).text
    blocks = [block.split("\n") for block in text.split("\n\n") if block.startswith("event: ")]
    return [(one[0].removeprefix("event: "), json.loads(one[1].removeprefix("data: "))) for one in blocks]


def test_all_nine_are_there_without_the_passcode_a_database_or_the_ai(settings, monkeypatch):
    from fastapi.testclient import TestClient

    from aisre.foundation.app import create_app
    from tests.conftest import PASSCODE
    down = settings.model_copy(update={"database_url": type(settings.database_url)("postgresql://nobody@127.0.0.1:1/none"), "passcode": type(settings.passcode)(PASSCODE)})
    with TestClient(create_app(down, database_wait=0.2), base_url="https://testserver") as client:
        assert client.get("/api/cases").status_code == 503
        assert [one["case"]["alarm"]["incident"] for one in client.get("/api/saved").json()] == ALL
        for name in ALL:
            body = client.get(f"/api/cases/{name}").json()
            assert body["steps"] and body["receipts"] and body["reports"] and body["recorded"]["model"] == "gemini-4-hydrogen"


def test_a_replay_gives_the_same_steps_and_ends_with_the_answer(client, quick):
    body = client.get("/api/cases/INC-010").json()
    played = events(client, "/api/cases/INC-010/live?replay=true")
    assert [data["step"] for name, data in played if name == "step"] == body["steps"]
    assert {data["receipt"]["number"] for name, data in played if name == "step" and data["receipt"]} == {one["number"] for one in body["receipts"]}
    cases = [data for name, data in played if name == "case"]
    assert {one["state"] for one in cases[:-1]} == {"working"} and cases[-1] == body["case"] and played[-1][0] == "end"
    assert [one["ai_calls"] for one in cases[:-1]] == sorted(one["ai_calls"] for one in cases[:-1]) and cases[0]["ai_calls"] == 0  # it doesn't know the end yet


def test_who_comes_back_halfway_gets_only_the_rest(client, quick):
    steps = client.get("/api/cases/INC-010").json()["steps"]
    rest = [data["step"]["number"] for name, data in events(client, "/api/cases/INC-010/live?replay=true&after=6") if name == "step"]
    assert rest == [one["number"] for one in steps[6:]]


def test_a_replay_starts_nothing_and_saves_nothing(client, quick, monkeypatch):
    from aisre.gateway import gemini
    asked = []
    monkeypatch.setattr(gemini, "_send", lambda *what: asked.append(what))
    money = client.get("/api/money").json()
    events(client, "/api/cases/INC-004/live?replay=true")
    assert not asked and client.get("/api/cases").json() == [] and client.get("/api/money").json() == money


def test_it_is_faster_than_it_ran_but_every_step_can_be_read(monkeypatch):
    waited = []

    async def sleep(seconds):
        waited.append(seconds)
    monkeypatch.setattr(live.asyncio, "sleep", sleep)

    async def play(name):
        shelf = Saved()
        return [one async for one in live.replay(shelf, shelf.number(name))]
    for name in ALL:
        waited.clear()
        asyncio.run(play(name))
        case = Saved().case(Saved().number(name))
        assert min(waited) >= 0.2 and sum(waited) < min(case.seconds, 40), name


def test_a_case_of_the_database_plays_again_too(store, settings, quick, request):
    run(store, settings, verdict())  # before the server starts, or its worker could take this case
    played = events(request.getfixturevalue("client"), "/api/cases/1/live?replay=true")
    assert [data["step"]["number"] for name, data in played if name == "step"] == [one.number for one in store.steps(1)]


def test_the_receipts_of_a_saved_case_can_be_opened_and_measured_again(client):
    lines = client.get("/api/cases/INC-010/receipts/3").json()["lines"]
    assert lines and "waiting for a database connection" in lines[0]["text"]
    assert client.post("/api/cases/INC-010/receipts/3/again").json()["result"] == "same"


@pytest.mark.parametrize("name", ["INC-999", "INC-01", "inc-010", "..", "0", "-1", "9" * 40, "1.5", "²"])
def test_what_is_not_there(client, name):
    for address in (f"/api/cases/{name}", f"/api/cases/{name}/live", f"/api/cases/{name}/live?replay=true"):
        assert client.get(address).status_code == 404


def test_a_saved_case_cannot_be_started(signed_in):
    assert signed_in.post("/api/cases/INC-010/start").status_code == 409


def test_nothing_personal_is_in_the_saved_cases():
    for file in Saved().folder.rglob("*.json"):
        body = json.loads(file.read_text())
        assert hide(body) == body, file.name


@pytest.mark.parametrize("name", ALL)
def test_a_saved_case_is_the_kept_real_run(name):
    """The seconds, the cost and the answer are what the results of that run say."""
    from aisre.proof.run_all import RESULTS
    shelf = Saved()
    case, recorded = shelf.case(shelf.number(name)), shelf.recorded(name)
    [row] = [row for row in map(json.loads, RESULTS.read_text().splitlines()) if (row["incident"], row["at"]) == (name, recorded["at"])]
    assert row["real"] and (row["state"], row["ai_calls"], row["version"]) == (case.state, case.ai_calls, recorded["version"])
    assert abs(row["usd"] - case.usd) < 0.0001 and abs(row["seconds"] - case.seconds) < 1.5
    assert [one["sentence"] for one in row["causes"]] == [one.sentence for one in shelf.causes(case.number)]
