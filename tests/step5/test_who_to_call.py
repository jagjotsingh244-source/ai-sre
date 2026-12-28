"""Who was there on that day, not today."""

import json
from datetime import date

from aisre.report.people import who_to_call
from tests.step2.practice import SETTINGS, alarm, at
from tests.step5.practice import idea, run, verdict

TEAM = json.loads(SETTINGS.team_file.read_text())


def called(name, day, files=(), **more):
    return [one.split(":")[0] for one in who_to_call(TEAM, alarm(name), day, list(files), **more)]


def test_inc_010_calls_daniel_and_wei(store, settings):
    run(store, settings, verdict())
    call = store.reports(1)[0].call
    assert sorted(one.split(":")[0] for one in call) == ["Daniel Okafor", "Wei Chen"]
    assert "wrote the change" in next(one for one in call if one.startswith("Daniel")) and "P1" in next(one for one in call if one.startswith("Wei"))


def test_inc_007_calls_sofia_because_marcus_is_on_leave(store, settings):
    run(store, settings, verdict(causes=[idea(change="cd8df66", family="code regression")], action="undo one change"), name="INC-007")
    call = store.reports(1)[0].call
    assert call[0].startswith("Sofia Marquez") and "Marcus Lee is on call, but on leave" in call[0]
    assert not any(one.startswith("Marcus") for one in call)


def test_the_team_whose_alarm_went_off_is_told_too():
    assert called("INC-010", date(2026, 11, 12), ["app/notifications.py"]) == ["Hannah Brooks", "Daniel Okafor", "Wei Chen"]


def test_wrong_charges_go_to_the_payments_lead_and_finance():
    assert called("INC-013", date(2026, 11, 17), ["app/checkout.py"], wrong_charges=True) == ["Priya Nair", "Finance"]
    assert called("INC-013", date(2026, 11, 27), ["app/checkout.py"], wrong_charges=True) == ["Daniel Okafor", "Priya Nair", "Finance"]


def test_the_week_ends_on_monday_and_leave_includes_its_last_day():
    assert called("INC-013", date(2026, 11, 15)) == ["Daniel Okafor"]
    assert called("INC-013", date(2026, 11, 16)) == ["Priya Nair"]
    assert called("INC-013", date(2026, 10, 30), ["app/cart.py"])[0] == "Sofia Marquez"


def test_when_a_whole_team_is_away_it_says_so_and_calls_the_platform_lead():
    call = who_to_call(TEAM, alarm("INC-001"), date(2026, 12, 23), ["app/worker.py"])
    assert [one.split(":")[0] for one in call] == ["Wei Chen"] and "nobody from the growth team is there" in call[0].lower()


def test_without_a_change_the_place_of_the_fault_counts_not_only_the_alarm():
    assert called("INC-010", at("2026-11-12 14:09").date(), fault_in="postgres")[0] == "Wei Chen"
    assert called("INC-010", at("2026-11-12 14:09").date(), fault_in="nonsense")[0] == "Daniel Okafor"
