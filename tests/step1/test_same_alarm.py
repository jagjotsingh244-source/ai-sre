import copy
from concurrent.futures import ThreadPoolExecutor

import pytest

from aisre.foundation.forms import Alarm
from aisre.timeline.store import Store
from tests.step1 import examples


def alarm(**changes):
    return Alarm.model_validate({"incident": "INC-900", "alerts": [examples.ALERT | changes]})


@pytest.fixture
def store(database):
    with Store(database) as store:
        yield store


def test_twenty_sent_together_are_one_case(database):
    # Two stores, like two servers that know nothing of each other: only the database can stop the second case.
    with Store(database) as one, Store(database) as two, ThreadPoolExecutor(20) as crowd:
        numbers = list(crowd.map(lambda i: (one, two)[i % 2].add_case(alarm())[0].number, range(20)))
        assert len(set(numbers)) == 1
        assert len(one.cases()) == 1


@pytest.mark.parametrize("again", [
    {"started_at": "2026-01-05T15:30:00+05:30"},  # the same moment on an Indian clock
    {"value": 0.5}, {"alert_id": "ALR-2"}, {"symptom": " 5xx error rate above 5% "},
])
def test_sent_again_it_is_still_the_same_alarm(store, again):
    first, is_new = store.add_case(alarm())
    assert is_new
    assert store.add_case(alarm(**again)) == (first, False)


@pytest.mark.parametrize("other", [
    {"service": "cart"}, {"symptom": "slow"}, {"severity": "P2"}, {"started_at": "2026-01-05T10:01:00Z"}])
def test_another_alarm_is_another_case(store, other):
    assert store.add_case(alarm())[0].number != store.add_case(alarm(**other))[0].number


def test_the_order_and_the_time_of_sending_do_not_matter(store):
    two = {"incident": "INC-900", "received_at": examples.NOW, "alerts": [examples.ALERT, examples.ALERT | {"service": "cart"}]}
    turned = copy.deepcopy(two) | {"received_at": "2026-01-05T11:00:00Z"}
    turned["alerts"].reverse()
    assert store.add_case(Alarm.model_validate(two))[0].number == store.add_case(Alarm.model_validate(turned))[0].number


def test_the_first_case_keeps_what_it_already_did(store):
    first = store.add_case(alarm())[0]
    store.set_state(first.number, "working")
    store.add_step(first.number, "measure", seconds=1)
    again = store.add_case(alarm())[0]
    assert (again.number, again.state, again.seconds) == (first.number, "working", 1)


def test_sending_again_uses_up_no_case_number(store):
    for _ in range(5):
        store.add_case(alarm())
    assert store.add_case(alarm(service="cart"))[0].number == 2
