"""Every sentence of the agent was once looked up in the records by hand: 123 true, 9 wrong. The check has to tell them apart."""

import pytest

from tests.step15.practice import MARKS, says

WRONG = {
    ("INC-002", "how_bad.4"): "13:30 is when the trouble behind an alarm began, not when it rang",
    ("INC-002", "how_we_know.3"): "601 was measured from 13:00 to 13:35. That doesn't cover",
    ("INC-003", "how_bad.4"): "13 of 977 is the number for 03:10 to 03:35, not for 03:15 to 03:28",
    ("INC-004", "happened.1"): "345 was measured from 18:15 to 18:40. That doesn't cover",
    ("INC-004", "how_bad.3"): "18:18 is when the trouble behind an alarm began, not when it rang",
    ("INC-005", "how_we_know.3"): "4 was measured from 10:35 to 11:02. That doesn't cover",
    ("INC-007", "how_bad.3"): "10:01 is when the trouble behind an alarm began, not when it rang",
    ("INC-008", "how_bad.1"): "314 of 2,627 is the number for 09:13 to 09:47, not for 09:14 to 09:17",
}
NOT_CAUGHT = ("INC-008", "how_we_know.3")  # the time for one email, called the time for a batch. Number and minutes are real, and no receipt says what the number isn't


def marked(mark):
    return [pytest.param(one, id=f"{one['incident']} {one['claim']}") for one in MARKS if one["mark"] == mark]


def test_nothing_is_left_out():
    assert {(one["incident"], one["claim"]) for one in MARKS if one["mark"] == "wrong"} == {*WRONG, NOT_CAUGHT}
    assert [len(marked(mark)) for mark in ("true", "wrong", "not shown")] == [123, 9, 6]


@pytest.mark.parametrize("one", marked("wrong"))
def test_the_wrong_ones(one):
    place = (one["incident"], one["claim"])
    if place == NOT_CAUGHT:
        assert says(one) is None  # if this fails one day, the README may say nine of nine
    else:
        assert WRONG[place] in says(one)


@pytest.mark.parametrize("one", marked("true"))
def test_a_true_one_is_never_refused(one):
    assert says(one) is None
