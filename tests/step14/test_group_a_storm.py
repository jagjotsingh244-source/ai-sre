"""An alarm joins a case or opens a new one, before anything runs. The database decides, so two at the same moment can't open two cases for one problem."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import pytest

from aisre.foundation.cases import work_on
from aisre.intake.storm import why_together
from aisre.proof.fake_ai import FakeAI, good
from aisre.timeline.store import Store
from tests.step14.practice import made_up, one_by_one, take
from tests.step2.practice import NAMES, alarm
from tests.step5.practice import rounds_for, verdict


def cases_of(store, alarms):
    return [take(store, one).case.number for one in alarms]


# The rule

@pytest.mark.parametrize("one, other, together", [
    (made_up("checkout"), made_up("payment", 120), True), (made_up("payment"), made_up("checkout", 120), True), (made_up("checkout"), made_up("payment", 121), False),
    (made_up("web-2"), made_up("web-2", 1800), True), (made_up("web-2"), made_up("web-2", 1801), False),
    (made_up("checkout"), made_up("notifications"), False), (made_up("cart"), made_up("auth"), False), (made_up("web-2"), made_up("postgres"), False), (made_up("edge"), made_up("notifications"), False),
])
def test_the_rule(store, one, other, together):
    """Whichever of the two comes first."""
    for first, second in ((one, other), (other, one)):
        assert bool(why_together(second.alerts[0], first.alerts)) == together
    assert len(set(cases_of(store, [one, other]))) == (1 if together else 2)


def test_the_reason_says_which_rule_it_was():
    said = lambda new, *there: why_together(new.alerts[0], [one.alerts[0] for one in there]).text
    assert said(made_up("checkout"), made_up("payment")) == "Checkout needs payment, and both began at 10:00"
    assert said(made_up("postgres", 70), made_up("cart")) == "Cart needs postgres, and they began 70 seconds apart"
    assert said(made_up("cart", 600), made_up("cart")) == "The same part, and they began 10 minutes apart"


def test_the_same_part_never_goes_on_forever(store):
    """Each one is 20 minutes after the last. The third is 40 minutes after the first, so it's a new problem."""
    assert cases_of(store, [made_up("web-2", 1200 * place) for place in range(3)]) == [1, 1, 2]


def test_of_two_cases_the_one_of_the_same_part_gets_it(store):
    assert cases_of(store, [made_up("postgres"), made_up("cart", 600), made_up("cart", 60, symptom="slow")]) == [1, 2, 2]


# The practice incidents

@pytest.mark.parametrize("dice", [None, 1, 2, 3, 4, 5])
def test_the_storm_is_three_cases(store, dice):
    alarms = one_by_one("INC-008", dice)
    of = {}
    for one in alarms:
        of.setdefault(take(store, one).case.number, Counter())[one.alerts[0].service] += 1
    assert len(store.cases()) == 3 and sum(of[1].values()) + sum(of[2].values()) + sum(of[3].values()) == 20
    small, disk, big = sorted(of.values(), key=lambda some: ("postgres" in some, "web-2" in some))
    assert small == {"notifications": 4} and disk == {"web-2": 2} and sum(big.values()) == 14


@pytest.mark.parametrize("name", [one for one in NAMES if one != "INC-008"])
def test_every_other_incident_stays_one_case(store, name):
    assert set(cases_of(store, one_by_one(name))) == {1} and len(store.case(1).alarm.alerts) == len(alarm(name).alerts)


def test_alarms_from_other_records_never_join(store):
    assert cases_of(store, [made_up("checkout"), made_up("payment", incident="INC-901")]) == [1, 2]


# The database

def test_twenty_at_the_same_moment_and_two_servers_make_no_second_case(database):
    """The storm's alarms of one problem, all at once. Two stores that know nothing of each other."""
    many = [made_up(part, symptom=f"trouble {number}") for number in range(5) for part in ("postgres", "cart", "auth", "catalog")]
    with Store(database) as one, Store(database) as two, ThreadPoolExecutor(20) as crowd:
        take(one, many[0])
        numbers = list(crowd.map(lambda place: take((one, two)[place % 2], many[place]).case.number, range(20)))
        assert set(numbers) == {1} and len(one.cases()) == 1
        assert sorted(alert.symptom for alert in one.case(1).alarm.alerts) == sorted(alert.alerts[0].symptom for alert in many)


def test_sent_again_it_joins_nothing_twice(store):
    take(store, made_up("payment"))
    assert (first := take(store, made_up("checkout"))).why and not first.new
    again = take(store, made_up("checkout"))
    assert (again.case.number, again.new, again.why) == (1, False, None)
    assert len(store.case(1).alarm.alerts) == 2 and len(store.joined(1)) == 1


def test_an_alarm_that_came_in_a_bundle_is_there_already(store):
    """Monitoring can send several in one message. Then they're one case, and one of them alone is no news."""
    whole = alarm("INC-008")
    assert take(store, whole).new
    assert [take(store, one).new for one in one_by_one("INC-008")] == [False] * 20 and len(store.cases()) == 1 and not store.joined(1)


def test_a_case_of_another_server_gets_no_alarm(database):
    """Nobody knows if the other one is awake. A second case is better than an alarm that nobody looks at."""
    with Store(database, server="the owner's Mac") as mac, Store(database, server="the live server") as live:
        assert take(mac, made_up("payment")).new and take(live, made_up("checkout")).new
        assert not take(live, made_up("payment")).new  # the very same alarm still has only one case


def test_a_case_can_not_get_too_long_to_be_read(store):
    for number in range(103):
        take(store, made_up("web-2", symptom=f"trouble {number}"))
    assert len(store.case(1).alarm.alerts) == 100 and len(store.cases()) == 1 and sum(one.late for one in store.joined(1)) == 3


# What happens with a joined one

def test_an_urgent_one_moves_a_waiting_case_to_the_front(store):
    take(store, made_up("web-2", severity="P3"))
    take(store, made_up("cart", severity="P4"))
    assert not take(store, made_up("postgres", severity="P1")).late
    assert store.take_next().number == 2


def test_in_a_waiting_case_it_is_looked_at_with_the_others(store, settings):
    whole = alarm("INC-010")
    for one in one_by_one("INC-010"):
        take(store, one)
    store.set_state(1, work_on(store.take_next(), store, settings, FakeAI([good(one) for one in (*rounds_for("INC-010"), verdict())])))
    assert store.case(1).state == "cause found"
    assert [one.symptom for one in store.case(1).alarm.alerts] == [one.symptom for one in whole.alerts]
    assert store.case(1).frozen_at == min(one.fired_at for one in whole.alerts)


@pytest.mark.parametrize("state", ["working", "cause found", "can't tell", "stopped", "waiting for the AI"])
def test_once_the_work_began_it_only_gets_listed(store, state):
    take(store, made_up("payment"))
    store.take_next()
    store.set_clock(1, store.case(1).created_at, None)
    store.set_state(1, state)
    before = store.case(1)
    taken = take(store, made_up("checkout"))
    assert taken.late and not taken.new and store.case(1) == before  # nothing starts, and nothing is paid
    assert [(one.late, one.alert.service) for one in store.joined(1)] == [(True, "checkout")] and store.take_next() is None and not store.steps(1)


def test_a_case_that_was_started_again_keeps_its_alarms(store):
    """Its receipts are from the first try. Another alarm could change its clock."""
    take(store, made_up("payment"))
    store.take_next()
    store.set_clock(1, store.case(1).created_at, None)
    store.set_state(1, "stopped")
    store.start_again(1)
    assert take(store, made_up("checkout")).late and len(store.case(1).alarm.alerts) == 1


# Its own case

def test_a_waiting_one_moves_out_completely(store):
    take(store, made_up("payment", severity="P4"))
    take(store, made_up("checkout"))
    [joined] = store.joined(1)
    own = store.own_case(1, joined.number)
    assert own.number == 2 and [one.service for one in own.alarm.alerts] == ["checkout"] and own.state == "waiting"
    assert [one.service for one in store.case(1).alarm.alerts] == ["payment"] and not store.joined(1)
    assert store.take_next().number == 2  # the urgent one took its place in the line with it


def test_one_that_was_looked_at_stays_in_the_answer_but_belongs_to_its_own_case(store):
    """The answer names its alarms by number, and measuring again has to give the same. So the old case keeps what it looked at."""
    take(store, made_up("payment"))
    take(store, made_up("checkout"))
    store.take_next()
    store.set_state(1, "cause found")
    own = store.own_case(1, store.joined(1)[0].number)
    assert len(store.case(1).alarm.alerts) == 2 and store.joined(1)[0].own_case == own.number == 2


def test_it_moves_only_once_and_never_joins_again(store):
    take(store, made_up("payment"))
    store.take_next()
    take(store, made_up("checkout"))
    number = store.joined(1)[0].number
    assert store.own_case(1, number) and store.own_case(1, number) is None and store.own_case(1, 99) is None
    assert take(store, made_up("checkout")).case.number == 2 and len(store.cases()) == 2


def test_two_clicks_at_once_open_one_case(database):
    with Store(database) as one, Store(database) as two, ThreadPoolExecutor(8) as crowd:
        take(one, made_up("payment"))
        one.take_next()
        take(one, made_up("checkout"))
        number = one.joined(1)[0].number
        opened = list(crowd.map(lambda place: (one, two)[place % 2].own_case(1, number), range(8)))
        assert sum(case is not None for case in opened) == 1 and len(one.cases()) == 2


# With the Judge

def test_grouping_first_leaves_one_problem_for_the_judge(store, settings):
    """Split a storm still has to do its work if two problems came in one message, or in parts that need each other."""
    from aisre.judge.split_storm import problems
    from aisre.judge.weigh import Verdict
    from tests.step7.practice import storm
    for one in one_by_one("INC-008"):
        take(store, one)
    big = next(case for case in store.cases() if any(one.service == "postgres" for one in case.alarm.alerts))
    assert not {"notifications", "web-2"} & {one.service for one in big.alarm.alerts}
    assert len(problems(Verdict.model_validate(storm()), alarm("INC-008"))) == 3
