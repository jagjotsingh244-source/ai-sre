"""The part that watches after a change: it asks the shop itself, believes nobody, and saves one answer."""

import ast
import json
import urllib.request
from datetime import timedelta
from pathlib import Path

import pytest

import aisre
from aisre.recovery.watch import Recoveries
from aisre.shop import keeper as keeping
from aisre.shop.keeper import Keeper
from aisre.shop.minutes import MINUTE
from tests.step10.practice import copy_of_the_shop, free_port
from tests.step11.practice import BAD, a_case, a_fix, running_shop
from tests.step12.practice import CHANGED, FIRST, GOOD, NOON, after, row, seen, told_done


class Shop:
    """What the shop says when somebody looks. The test turns it."""

    def __init__(self):
        self.says = seen([])

    def __call__(self):
        return self.says


@pytest.fixture
def watched(store, settings, clock):
    clock.now, shop, fix = CHANGED, Shop(), a_fix()
    number = a_case(store, fix)
    name = told_done(store, number, fix, clock)
    shop.says = seen([], fixed={"number": name, "at": CHANGED.isoformat(), "version": GOOD})
    return Recoveries(store, settings, shop, clock), shop, number, name


def test_nothing_is_said_before_a_change_was_made(store, settings, clock):
    number = a_case(store, a_fix())
    recoveries = Recoveries(store, settings, Shop(), clock)
    recoveries.look_once()
    assert recoveries.status(number) is None and store.recoveries(number) == []


def test_the_good_minutes_count_up_and_the_answer_is_saved_once(watched, store, clock):
    recoveries, shop, number, name = watched
    for minutes in range(5):
        clock.now, shop.says["minutes"] = after(minutes), row(*[0] * minutes)
        recoveries.look_once()
        said = recoveries.status(number)
        assert said["answer"] is None and said["good"] == minutes and store.recoveries(number) == []
        assert f"{minutes} of 5 good minutes" in said["title"]
    clock.now, shop.says["minutes"] = after(5), row(*[0] * 5)
    recoveries.look_once()
    recoveries.look_once()
    [kept] = store.recoveries(number)
    assert kept.answer == "fixed" and kept.fix == name and len(kept.minutes) == 5
    shop.says = {"on": False, "off": "The practice shop is off"}  # later nobody has to ask the shop any more
    assert recoveries.status(number)["title"] == "Fixed" and recoveries.status(number)["undo"]


def test_told_done_while_the_shop_is_still_broken(watched, store, clock):
    """Halfway. The decisions say "done", and the customers still can't pay."""
    recoveries, shop, number, _ = watched
    shop.says = seen(row(*[{"version": BAD, "failed": 57}] * 10), fixed=None, fixes={})
    clock.now = after(10)
    recoveries.look_once()
    assert [one.answer for one in store.recoveries(number)] == ["not fixed"]
    said = recoveries.status(number)
    assert said["title"] == "Not fixed" and "285 of 500" in " ".join(said["says"]) and "two new yeses" in " ".join(said["says"])


def test_health_says_ok_while_it_says_not_fixed(settings, store, clock, monkeypatch):
    """A real copy of the shop, broken and called "done". Only the ten minutes are made up here, from what its customers really saw."""
    with running_shop(settings, monkeypatch) as (keeper, there):
        fix = a_fix(live=keeper.version)
        number = a_case(store, fix)
        told_done(store, number, fix, clock)
        from tests.step10.test_running_shop import _paid, _wait
        _wait(lambda: len(_paid(keeper)) >= 40)
        paid = _paid(keeper)
        with urllib.request.urlopen(f"http://127.0.0.1:{keeper.port}/health", timeout=5) as answer:
            health = json.load(answer)
        version = keeper.version
    failed = sum(not worked for worked, _ in paid)
    assert health["ok"] is True and failed > 5
    shop = seen(row(*[{"version": version, "failed": failed, "all_of": max(60, len(paid))}] * 10), fixed=None)
    clock.now = after(10)
    recoveries = Recoveries(store, there, lambda: shop, clock)
    recoveries.look_once()
    assert [one.answer for one in store.recoveries(number)] == ["not fixed"]


def test_a_shop_that_is_off_is_too_few_to_tell(watched, store, clock):
    recoveries, shop, number, _ = watched
    shop.says = {"on": False, "off": "The practice shop is off"}
    clock.now = after(4)
    recoveries.look_once()
    assert store.recoveries(number) == [] and recoveries.status(number)["answer"] is None
    clock.now = after(10)
    recoveries.look_once()
    [kept] = store.recoveries(number)
    assert kept.answer == "too few to tell" and "The practice shop is off" in kept.why
    assert recoveries.status(number)["title"] == "Too few customers to tell"


def test_a_change_from_long_ago_gets_no_answer_out_of_nothing(watched, store, clock):
    """The app was off. The minutes are gone, and nothing is made up for them."""
    recoveries, shop, number, _ = watched
    clock.later(hours=2)
    recoveries.look_once()
    said = recoveries.status(number)
    assert store.recoveries(number) == [] and said["title"] == "Nobody watched this one" and said["answer"] is None and not said["watching"]


def test_a_failing_look_says_nothing_about_the_shop(watched, store, clock):
    recoveries, _, number, _ = watched
    broken = Recoveries(store, recoveries._settings, lambda: 1 / 0, clock)
    clock.now = after(10)
    with pytest.raises(ZeroDivisionError):
        broken.look_once()
    assert store.recoveries(number) == []


# It fits with the shop: the same minutes, the same rule for a failure, and what was normal

def _keeper(shop):
    keeper = Keeper(shop, free_port())
    keeper.records.mkdir(parents=True)
    keeper.version = GOOD
    keeper._new_period(NOON)
    return keeper


def _a_minute(keeper, at, failed, ms=400, all_of=100):
    for place in range(all_of):
        status = 500 if place < failed else 201
        keeper._tally.add(at, "checkout", status, ms)
        keeper._tally.add_checkout(at, status == 201, ms)
    keeper._close(at)


def test_the_shop_keeps_what_was_normal_before_its_alarm(monkeypatch):
    with copy_of_the_shop() as folder:
        keeper = _keeper(folder)
        for place, failed in enumerate((0, 0, 0, 43, 60, 60)):
            assert keeper.state()["before"] == []
            _a_minute(keeper, NOON + place * MINUTE, failed, 400 if failed == 0 else 600)
        state = keeper.state()
        assert state["alarm"] and [one["failures"] for one in state["before"]] == [0, 0, 0, 43]
        for place in range(6, 60):  # somebody takes an hour to say yes
            _a_minute(keeper, NOON + place * MINUTE, 60, 600)
        assert keeper.state()["before"] == state["before"] and len(keeper.state()["minutes"]) == keeping.SHOWN
        keeper._new_period(NOON + 61 * MINUTE)  # "put it back" doesn't take it away from whoever still counts
        assert keeper.state()["before"] == state["before"]


def test_the_alarm_and_this_part_count_the_same_failures():
    from aisre.recovery.count import judge
    with copy_of_the_shop() as folder:
        keeper = _keeper(folder)
        for place, failed in enumerate((0, 0, 0, 0, 60, 60)):
            _a_minute(keeper, NOON + place * MINUTE, failed)
        since = NOON + 5 * MINUTE + timedelta(seconds=30)
        for place in range(6, 11):
            _a_minute(keeper, NOON + place * MINUTE, 0)
        said = judge(keeper.state(), since, GOOD, NOON + 11 * MINUTE + MINUTE / 4)
        assert said.answer == "fixed" and [one.checkouts for one in said.minutes] == [100] * 5 and said.normal_ms == 400


def test_it_is_a_part_of_its_own_and_can_only_look():
    root = Path(aisre.__file__).parent / "recovery"
    for file in root.glob("*.py"):
        text = file.read_text()
        names = [name for node in ast.walk(ast.parse(text)) if isinstance(node, ast.ImportFrom) for name in (node.module, *(f"{node.module}.{one.name}" for one in node.names))]
        assert not any(name.startswith(("aisre.dispatcher", "aisre.approvals.approvals", "aisre.shop.keeper", "aisre.shop.client.ask", "aisre.shop.client.break_it", "aisre.shop.client.put_back")) for name in names), file.name
        assert "/health" not in text


assert FIRST  # the first whole minute after the change
