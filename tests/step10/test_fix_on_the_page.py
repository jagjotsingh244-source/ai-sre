"""A case of our shop that found its cause gets its fix by itself, and the page shows it."""

import json
import shutil

import pytest
from fastapi.testclient import TestClient

from aisre.foundation.app import create_app
from aisre.foundation.cases import open_desk
from aisre.intake.clock import freeze
from aisre.intake.records import OUR_RECORDS, records_of
from aisre.investigate.first_look import first_look
from aisre.lab.room import DockerOff
from aisre.timeline.saved import Saved
from tests.conftest import PASSCODE
from tests.step10.practice import copy_of_the_shop, free_port
from tests.step10.test_lab import Room, _never
from tests.step10.test_running_shop import _wait
from tests.step2.practice import SETTINGS


@pytest.fixture
def ours(settings):
    """A copy of the shop with the records of INC-002, as if it had happened there."""
    with copy_of_the_shop("9667caa3") as shop:
        there = shop / OUR_RECORDS / "INC-902"
        shutil.copytree(SETTINGS.incidents_folder / "INC-002", there)
        alarm = json.loads((there / "alert.json").read_text()) | {"incident": "INC-902"}
        yield settings.model_copy(update={"practice_shop": shop, "practice_shop_door": f"http://127.0.0.1:{free_port()}", "look_at_shop_every": 0.05}), alarm


def _files(shop):
    return {str(one): one.read_bytes() for one in shop.rglob("*") if one.is_file()}


def _investigated(settings):
    """The first look measures for real. The answer is the saved one of INC-002, because the fake AI can't write a new one."""
    def work(case, store):
        folder = records_of(case.alarm, settings)
        clock, saved = freeze(case.alarm, folder), Saved()
        store.set_clock(case.number, clock.at, clock.live_version)
        assert [found for found in first_look(open_desk(store.case(case.number), settings)) if found.receipt]
        store.finish(case.number, saved.causes(2), saved.reports(2)[-1], "cause found")
        return "cause found"
    return work


def test_from_the_alarm_to_a_tried_fix(ours):
    settings, alarm = ours
    before, room, off = _files(settings.practice_shop), Room("INC-002", _never), [True]

    def sometimes(*asked):
        if off[0]:
            raise DockerOff("Docker is off")
        return room(*asked)
    with TestClient(create_app(settings, work=_investigated(settings), room=sometimes), base_url="https://testserver") as page:
        page.post("/api/passcode", content=PASSCODE)
        number = page.post("/api/cases", json=alarm).json()["number"]
        read = lambda: page.get(f"/api/cases/{number}").json()
        _wait(lambda: read()["case"]["state"] not in ("waiting", "working"))
        assert read()["case"]["state"] == "cause found", read()["steps"][-1:]
        _wait(lambda: "Docker is off" in (read()["lab"] or ""))
        assert read()["fix"] is None
        off[0] = False  # it goes on by itself
        _wait(lambda: read()["fix"])
        body = read()
        assert body["fix"]["fix"]["title"] == "Go back to version 926948bf" and body["lab"] is None
        assert "our practice shop" in body["fix"]["fix"]["for"]
        assert page.app.state.store.without_a_fix() == []
    assert _files(settings.practice_shop) == before  # no tool and no lab wrote anything there


def test_a_recorded_incident_gets_none(settings, ours):
    ours_settings, _ = ours
    with TestClient(create_app(ours_settings, work=lambda case, store: "cause found"), base_url="https://testserver") as page:
        page.post("/api/passcode", content=PASSCODE)
        number = page.post("/api/cases", json=json.loads((SETTINGS.incidents_folder / "INC-010" / "alert.json").read_text())).json()["number"]
        _wait(lambda: page.get(f"/api/cases/{number}").json()["case"]["state"] == "cause found")
        assert page.get(f"/api/cases/{number}").json()["lab"] is None
        assert "fix" not in page.get("/api/cases/INC-010").json()
