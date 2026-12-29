"""Promise 16: it says "fixed" only after real checkouts worked for 5 minutes in a row.

With /health on "ok" and the shop still failing it says "not fixed". With under 300 checkouts it says "too few to tell"."""

import pytest

from aisre.recovery.count import judge
from tests.step11.conftest import clock, settings  # noqa: F401
from tests.step12.practice import CHANGED, GOOD, after, row, seen
from tests.step12.test_watches_the_shop import test_health_says_ok_while_it_says_not_fixed  # noqa: F401


def answer(*minutes):
    return judge(seen(row(*minutes)), CHANGED, GOOD, after(len(minutes))).answer


@pytest.mark.parametrize("minutes, says", [
    ([0] * 4, None), ([0] * 5, "fixed"), ([0, 0, 0, 0, 5, 0, 0, 0, 0], None), ([0, 0, 0, 0, 5, 0, 0, 0, 0, 0], "fixed"), ([5] * 10, "not fixed"), ([None] * 10, "too few to tell"),
])
def test_five_good_minutes_in_a_row_and_nothing_less(minutes, says):
    assert answer(*minutes) == says


def test_299_checkouts_are_too_few():
    sixty = [{"all_of": 60}] * 9
    assert answer(*sixty, {"all_of": 59}) == "fixed"  # it was already, after 300
    assert answer(*[{"all_of": 59}] * 10) == "too few to tell"
