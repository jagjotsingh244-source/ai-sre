"""Online, anybody watches one real repair with both yeses. It's a saved case like the others: it plays to the end, asks no AI, and no button changes anything."""

import json

import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.privacy import hide
from aisre.gateway import gemini
from aisre.proof.practice import INCIDENTS
from aisre.timeline.saved import Saved
from tests.conftest import PASSCODE
from tests.step8.test_play_it_again import events, quick  # noqa: F401

REPAIR = "INC-902"
PLAY = f"/api/cases/{REPAIR}/live?replay=true"


@pytest.fixture
def online(settings, monkeypatch):
    """The online app for somebody without the passcode. No database, no practice shop, and an AI that nobody may ask."""
    monkeypatch.setattr(gemini, "_send", lambda *what: pytest.fail("the AI was asked"))
    down = settings.model_copy(update={"database_url": type(settings.database_url)("postgresql://nobody@127.0.0.1:1/none"), "passcode": type(settings.passcode)(PASSCODE)})
    with TestClient(create_app(down, database_wait=0.2), base_url="https://testserver") as client:
        yield client


def test_a_visitor_sees_the_repair_to_the_end(online, quick):  # noqa: F811
    played = events(online, PLAY)
    said = [data["step"]["text"] for name, data in played if name == "step" and data["step"]["kind"] == "repair"]
    assert played[-1][0] == "end" and played[-2][1]["state"] == "cause found"
    assert "tried a fix on a copy" in said[0] and "first yes" in said[1] and "second yes" in said[2] and "926948bf" in said[3]
    assert [f"{good} of 5 good minutes" in text for good, text in enumerate(said[4:], 1)] == [True] * 5
    body = online.get(f"/api/cases/{REPAIR}").json()
    assert body["fix"]["fix"]["title"] and body["approval"]["stage"] == "done" and body["approval"]["ask"] is None
    assert [one["what"] for one in body["approval"]["signed"]][:2] and body["recovery"]["title"] == "Fixed" and body["recovery"]["good"] == 5


def test_who_comes_back_halfway_gets_only_the_rest(online, quick):  # noqa: F811
    steps = online.get(f"/api/cases/{REPAIR}").json()["steps"]
    rest = [data["step"]["number"] for name, data in events(online, f"{PLAY}&after={len(steps) - 3}") if name == "step"]
    assert rest == [one["number"] for one in steps[-3:]] and [one["number"] for one in steps] == list(range(1, len(steps) + 1))


def test_no_button_changes_anything_also_with_the_passcode(online):
    file = Saved().file(REPAIR)
    before = file.read_bytes()
    body = {"yes": 1, "code": "x", "fingerprint": "f"}
    doors = {"yes": body, "no": {"fingerprint": "f"}, "undo": {}, "start": {}}
    assert [online.post(f"/api/cases/{REPAIR}/{door}", json=sent).status_code for door, sent in doors.items()] == [401] * 4
    assert online.post("/api/passcode", content=PASSCODE).status_code == 204
    assert {online.post(f"/api/cases/{REPAIR}/{door}", json=sent).status_code for door, sent in doors.items()} <= {404, 409}
    assert file.read_bytes() == before


def test_every_receipt_opens_and_says_why_it_cannot_be_measured_again(online):
    receipts = online.get(f"/api/cases/{REPAIR}").json()["receipts"]
    for one in receipts:
        opened = online.get(f"/api/cases/{REPAIR}/receipts/{one['number']}")
        assert opened.status_code == 200 and opened.json()["receipt"]["number"] == one["number"]
        assert [line["line"] for line in opened.json()["lines"]] or not one["lines"]
    again = online.post(f"/api/cases/{REPAIR}/receipts/{receipts[0]['number']}/again")
    assert again.status_code == 409 and "only on its owner's Mac" in again.json()["detail"]


def test_it_says_that_new_ones_only_run_on_the_owners_mac(online):
    [one] = online.get("/api/repairs").json()
    assert one["name"] == REPAIR and "New ones only run on its owner's Mac" in one["recorded"]["note"]
    assert "built later" in one["recorded"]["note"]  # the check is younger than the repair, and nobody hides that
    assert "The shop's own minutes" in one["recorded"]["note"]


def test_the_nine_practice_cases_stay_nine(online):
    assert [one["name"] for one in online.get("/api/saved").json()] == list(INCIDENTS) == Saved().names()


def test_nothing_private_is_in_the_file():
    body = json.loads(Saved().file(REPAIR).read_text())
    assert hide(body) == body and "@" not in json.dumps(body).replace("@@", "")
