"""It never joins two alarms if neither part needs the other."""

import itertools

import pytest

from aisre.changes.needs import needs
from tests.step14.conftest import store  # noqa: F401
from tests.step14.practice import made_up, one_by_one, take
from tests.step2.practice import SETTINGS


@pytest.mark.parametrize("dice", [None, 7])
def test_the_storm_one_by_one_opens_exactly_three_cases(store, dice):  # noqa: F811
    for one in one_by_one("INC-008", dice):
        take(store, one)
    parts = [{one.service for one in case.alarm.alerts} for case in store.cases()]
    assert len(parts) == 3 and {"notifications"} in parts and {"web-2"} in parts and any("postgres" in some for some in parts)


def test_strangers_in_the_same_minute_stay_two_cases(store):  # noqa: F811
    strangers = [pair for pair in itertools.combinations(sorted(SETTINGS.known_services), 2) if not needs(*pair) and not needs(*pair[::-1])]
    assert ("checkout", "notifications") in strangers and ("postgres", "web-2") in strangers
    for place, pair in enumerate(strangers):  # each pair has records of its own
        one, other = (take(store, made_up(part, incident=f"INC-{100 + place}")) for part in pair)
        assert one.new and other.new and one.case.number != other.case.number, pair
