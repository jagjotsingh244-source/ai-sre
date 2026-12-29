"""Whose case is it? Two servers share one database: the live page and the Mac. Each one takes, stops and goes on only with its own."""

import psycopg
import pytest

from aisre.foundation.settings import Settings
from aisre.timeline.store import Store
from tests.step2.practice import alarm


@pytest.fixture
def two(database):
    with Store(database, server="the owner's Mac") as mac, Store(database, server="the live server") as live:
        yield mac, live


def test_a_case_belongs_to_the_server_that_got_the_alarm(two):
    mac, live = two
    case, _ = mac.add_case(alarm("INC-010"))
    assert case.server == "the owner's Mac"
    assert live.add_case(alarm("INC-010"))[0].server == "the owner's Mac"  # the same alarm again changes nothing
    assert live.take_next() is None and mac.take_next().number == case.number


def test_a_server_that_wakes_up_stops_only_its_own_left_over_cases(two):
    mac, live = two
    mine, _ = mac.add_case(alarm("INC-010"))
    theirs, _ = live.add_case(alarm("INC-001"))
    mac.take_next(), live.take_next()
    live.cut_off()
    assert mac.case(mine.number).state == "working" and live.case(theirs.number).state == "stopped"
    assert "server went down" in live.steps(theirs.number)[-1].text and not mac.steps(mine.number)


def test_a_case_that_waits_for_the_ai_is_only_woken_by_its_own_server(two):
    mac, live = two
    case, _ = mac.add_case(alarm("INC-010"))
    mac.take_next()
    mac.wait_for_ai(case.number, "It waits", case.created_at)
    assert live.next_wake() is None and live.take_next() is None
    assert mac.next_wake() == 0 and mac.take_next().number == case.number


def test_whoever_gets_the_click_on_try_again_takes_the_case_over(two):
    """It's stopped, so nobody works on it. And the other server may be gone for good."""
    mac, live = two
    case, _ = mac.add_case(alarm("INC-010"))
    mac.set_state(case.number, "stopped")
    assert live.start_again(case.number)
    assert mac.take_next() is None and live.take_next().server == "the live server"


def test_old_cases_without_a_name_stay_as_they_are(two, database):
    mac, live = two
    number = mac.add_case(alarm("INC-010"))[0].number
    with psycopg.connect(database) as db:
        db.execute("update cases set server = null, state = 'working'")
    for server in two:
        server.cut_off()
        assert server.take_next() is None and server.case(number).state == "working"


def test_the_live_server_and_the_mac_have_different_names():
    settings = Settings(_env_file=None, passcode="a-long-test-passcode", database_url="x")
    assert settings.server == "the owner's Mac"
    assert settings.model_copy(update={"k_service": "ai-sre"}).server == "the live server"
    assert settings.model_copy(update={"server_name": "my second Mac"}).server == "my second Mac"
