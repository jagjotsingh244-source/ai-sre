"""Fixed, not fixed, or too few to tell. Real checkouts decide, and nothing else."""

import pytest

from aisre.recovery.count import judge
from aisre.shop.minutes import MINUTE
from tests.step12.practice import BAD, BEFORE, CHANGED, GOOD, NOON, after, minute, row, seen


def ask(*minutes, now=None, version=GOOD, **more):
    return judge(seen(row(*minutes), **more), CHANGED, version, after(len(minutes)) if now is None else now)


def test_five_good_minutes_in_a_row_are_fixed():
    assert ask(0, 0, 0, 0).answer is None and ask(0, 0, 0, 0).good == 4
    said = ask(0, 0, 0, 0, 0)
    assert said.answer == "fixed" and said.good == 5 and "0 of 500" in said.why and "12:01 to 12:05" in said.why


def test_four_good_ones_and_a_bad_one_start_again_at_0():
    assert ask(0, 0, 0, 0, 5).good == 0
    assert ask(0, 0, 0, 0, 5, 0, 0, 0, 0).answer is None
    assert ask(0, 0, 0, 0, 5, 0, 0, 0, 0, 0).answer == "fixed"


def test_after_ten_minutes_without_that_its_not_fixed():
    assert ask(*[57] * 9).answer is None
    said = ask(*[57] * 10)
    assert said.answer == "not fixed" and "285 of 500" in said.why
    assert ask(*[57] * 6, 0, 0, 0, 0).answer == "not fixed"  # four good ones aren't five
    assert ask(*[57] * 10, 0, 0, 0, 0, 0).answer == "not fixed"  # and what comes later doesn't count


def test_one_in_a_hundred_is_too_many_and_one_in_two_hundred_isnt():
    assert ask(*[1] * 10).answer == "not fixed"
    assert ask(*[{"failed": 1, "all_of": 200}] * 5).answer == "fixed"


def test_299_checkouts_are_too_few_and_300_are_enough():
    assert ask(*[{"all_of": 60}] * 5).answer == "fixed"
    few = [{"all_of": 60}] * 4 + [{"all_of": 59}]
    assert ask(*few).answer is None  # more may still come
    said = ask(*few, *[{"all_of": 59}] * 5)
    assert said.answer == "too few to tell" and "295 checkouts" in said.why and "300" in said.why


def test_without_customers_there_is_no_answer():
    """A minute that nobody counted is missing. It's never a good one."""
    assert ask(0, 0, None, 0, 0, 0).good == 3
    said = ask(*[None] * 10)
    assert said.answer == "too few to tell" and said.good == 0 and "0 checkouts" in said.why
    assert judge({"on": False, "off": "The practice shop is off"}, CHANGED, GOOD, after(10)).answer == "too few to tell"
    assert ask(*[57] * 5, None, None, 57, 57, 57).answer == "not fixed"  # 300 were seen, and they fail


def test_the_minute_of_the_change_itself_doesnt_count():
    shop = seen([minute(NOON, 0), *row(0, 0, 0, 0)])
    assert judge(shop, CHANGED, GOOD, after(4)).good == 4
    shop = seen([minute(NOON, 90), *row(0, 0, 0, 0, 0)])
    assert judge(shop, CHANGED, GOOD, after(5)).answer == "fixed"


def test_a_minute_that_isnt_over_doesnt_count_as_missing():
    assert judge(seen(row(0, 0, 0)), CHANGED, GOOD, NOON + 4 * MINUTE + MINUTE / 60).good == 3


@pytest.mark.parametrize("ms, answer", [(800, "fixed"), (801, "not fixed")])
def test_normal_speed_is_the_speed_before_it_broke(ms, answer):
    said = ask(*[{"ms": ms}] * 10)
    assert said.answer == answer and said.normal_ms == 400
    assert answer == "fixed" or "801 ms" in said.why and "400 ms" in said.why


def test_a_bad_minute_before_the_alarm_isnt_called_normal():
    before = [*BEFORE, minute(NOON - 7 * MINUTE, 43, ms=9000), minute(NOON - 6 * MINUTE, 43, ms=9000)]
    assert ask(0, before=before).normal_ms == 400


@pytest.mark.parametrize("before", [[], [minute(NOON - 7 * MINUTE, 43)]])
def test_without_a_normal_speed_it_never_says_fixed(before):
    """A check that couldn't be done isn't a check that passed."""
    said = ask(*[0] * 10, before=before)
    assert said.answer == "too few to tell" and "normal speed" in said.why


def test_failing_emails_count_too():
    """The checkouts are fine while guests get no emails, so checkouts alone would say "fixed" without any fix."""
    assert ask(*[{"emails_failed": 60}] * 10).answer == "not fixed"
    assert ask(*[{"emails_failed": 60}] * 10, services=["notifications"]).answer == "not fixed"
    none = [{"emails": None, "emails_failed": None}] * 10
    assert ask(*none).answer == "fixed" and ask(*none, services=["notifications"]).answer == "too few to tell"


def test_another_version_in_the_meantime_ends_it_without_a_guess():
    said = ask(0, 0, 0, {"version": BAD, "failed": 57}, now=after(4))
    assert said.answer == "too few to tell" and "Another version" in said.why
    assert ask(0, 0, 0, 0, 0, {"version": BAD, "failed": 57}).answer == "fixed"  # it was, by then


def test_told_done_while_the_shop_still_runs_the_broken_version():
    """Nobody has to believe whoever says "done"."""
    said = ask(*[{"version": BAD, "failed": 57}] * 10)
    assert said.answer == "not fixed"
    assert ask(*[{"version": BAD}] * 10).answer != "fixed"  # nothing fails, but it isn't this fix that did it


# The shop slows down with more customers, so a rush is compared with a rush

QUIET = [minute(NOON - back * MINUTE, all_of=200, ms=107) for back in range(12, 8, -1)]
RUSH = minute(NOON - 8 * MINUTE, all_of=1499, ms=413)


@pytest.mark.parametrize("ms, answer", [(408, "fixed"), (900, "not fixed")])
def test_a_rush_is_compared_with_the_rush_before_it_broke(ms, answer):
    """The real minutes of the practice shop on 29 December: 107 ms with 200 customers, 413 ms with 1,500."""
    said = ask(*[{"all_of": 1500, "ms": ms}] * 10, before=[*QUIET, RUSH])
    assert said.answer == answer and said.normal_ms == 413


def test_without_a_minute_that_was_as_busy_normal_isnt_known():
    said = ask(*[{"all_of": 1500, "ms": 408}] * 10, before=QUIET)
    assert said.answer == "too few to tell" and "as many customers" in said.why


def test_one_minute_is_one_minute():
    from datetime import timedelta

    from aisre.recovery.watch import minutes
    assert [minutes(timedelta(seconds=seconds)) for seconds in (62, 780)] == ["1 minute", "13 minutes"]
