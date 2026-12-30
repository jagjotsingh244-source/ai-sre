"""A real number next to the wrong minutes or under the wrong name. Made-up receipts, and sentences that nobody has written yet."""

from datetime import UTC, datetime

import pytest

from aisre.check.same_number import in_the_wrong_place, not_on_them
from aisre.foundation.forms import Receipt

SERVICES = {"checkout", "cart", "payment"}


def at(clock, day=12):
    return datetime(2026, 11, day, *map(int, clock.split(":")), tzinfo=UTC)


def receipt(tool="read_number", start="14:03", end="14:24", **more):
    return Receipt(**{"number": 1, "case": 1, "run": 1, "tool": tool, "question": "?", "asked": {"service": "checkout"}, "sources": ["checkout"], "fields": [], "value": None, "normal": None,
                      "file": "metrics.csv", "lines": [], "data_from": at(start), "data_to": at(end), "read_at": at(end), "notes": []} | more)


FAILED = receipt(value="978 of 2,418 requests failed", normal="0 of 3,375 requests failed, 13:30 to 14:01")
SLOW = receipt(value=8000.0, normal="334 to 487, 13:30 to 14:01", notes=["The value is the highest. It went from 7139 to 8000"])
FIRST = receipt("find_start", "13:30", "14:24", value="2026-11-12 14:03:01", normal="0 of 3,375 requests failed, 13:30 to 14:01", notes=["At 14:03, 31 of 111 checkout requests failed"], asked={})
CHANGED = receipt("list_changes", "14:02", "14:09", notes=["db.pools.checkout: 50 to 5"], asked={})
ALARMS = receipt("list_alarms", "14:03", "14:14", asked={}, value="2 alarms from 2 services", notes=[
    "Alarm 1 rang at 14:09, and the trouble behind it began at 14:03. checkout, P1: failing", "Alarm 2 rang at 14:14, and the trouble behind it began at 14:03. cart, P2: failing"])
ALL = [FAILED, SLOW, FIRST, CHANGED, ALARMS]


def wrong(text, receipts=ALL, first=at("13:30"), last=at("14:25")):
    return in_the_wrong_place(text, receipts, first, last, SERVICES)


@pytest.mark.parametrize("text", [
    "From 14:03 to 14:24, 978 of 2,418 requests failed.", "978 of 2,418 requests failed between 2026-11-12 14:03 and 14:25.", "Since 14:03:01, 978 of 2,418 requests failed.",
    "Before 14:02, 0 of 3,375 requests failed. After 14:02, 978 of 2,418 did.", "Until 14:03, 0 of 3,375 requests failed.",
    "At 14:03, 31 of 111 requests failed.", "From 14:03 to 14:24, 978 of 2,418 requests failed, starting with 31 of 111 requests at 14:03.", "978 of 2,418 requests failed.",  # no minutes, nothing to compare
    "From 14:03 to 14:24 requests took 7139 to 8000 ms instead of 334 to 487 ms.", "From 14:05 to 14:10 requests took up to 8 seconds.", "Requests took 334 to 487 ms before 14:02.",
    "From 14:03 to 14:24 the pool had 5 connections instead of 50.",  # a setting isn't counted over minutes
    "From 14:03 to 14:24, about 4 in 10 requests failed.", "978 of 2,418 requests failed and it didn't get better until 14:24.",
    "The 978 of 2,418 checkout requests failed.", "In checkout, 978 of 2,418 requests failed.", "In cart, 0 of 9 requests failed.",
    "2 alarms went off between 14:09 and 14:14.", "At 14:09, checkout triggered a P1 alarm.", "An alarm rang at 14:09, 6 minutes after the trouble began at 14:03.",
    "At 14:02:13 a new version triggered the errors, 7 minutes before the alarm.", "The trouble behind both alarms began at 14:03.",
])
def test_what_is_right_stays(text):
    assert wrong(text) == []


@pytest.mark.parametrize("text, why", [
    ("From 14:05 to 14:10, 978 of 2,418 requests failed.", "978 of 2,418 is the number for 14:03 to 14:24, not for 14:05 to 14:10"),
    ("Since 14:10, 978 of 2,418 requests failed.", "not for 14:10 to 14:25"),
    ("978 of 2,418 requests failed before 14:10.", "not for 13:30 to 14:10"),
    ("From 14:03 to 14:24, 31 of 111 requests failed.", "31 of 111 is the number for 14:03, not for 14:03 to 14:24"),
    ("From 14:03 to 14:24, 0 of 3,375 requests failed, and from 13:30 to 14:01, 978 of 2,418 did.", "0 of 3,375 is the number for 13:30 to 14:01"),  # swapped
    ("From 13:30 to 14:24 requests took 7139 to 8000 ms.", "7139 was measured from 14:03 to 14:24. That doesn't cover 13:30 to 14:24"),
    ("From 14:03 to 14:24 requests took 334 to 487 ms.", "334 was measured from 13:30 to 14:01"),  # the normal time, called the time of the bad minutes
    ("978 of 2,418 cart requests failed.", "978 of 2,418 was counted for checkout, not for cart"),
    ("In cart, 978 of 2,418 requests failed.", "978 of 2,418 was counted for checkout, not for cart"),
    ("At 14:03, checkout triggered a P1 alarm.", "14:03 is when the trouble behind an alarm began, not when it rang"),
    ("2 alarms went off from 14:03 to 14:14.", "14:03 is when the trouble behind an alarm began"),
    ("Two alarms went off at 14:03: one for checkout and one for cart.", "The alarms rang at 14:09, 14:14"),
    ("From 14:03 to 14:24, 978 of 2,418 requests failed, starting with 31 of 111 requests at 14:05.", "31 of 111 is the number for 14:03"),
    ("An alarm fired at 14:11.", "14:11 is no time when one of these alarms rang"),
])
def test_what_is_wrong_says_why(text, why):
    assert any(why in one for one in wrong(text)), wrong(text)


def test_the_number_itself_is_real_so_the_older_check_lets_it_pass():
    assert not_on_them("From 14:03 to 14:10, 978 of 2,418 cart requests failed.", [FAILED, CHANGED, receipt(end="14:10")]) == []


def test_records_that_go_past_midnight():
    night = receipt(value="13 of 977 requests failed", data_from=at("23:50"), data_to=at("00:20", 13))
    see = lambda text: wrong(text, [night], at("23:30"), at("00:40", 13))
    assert see("From 23:50 to 00:20, 13 of 977 requests failed.") == [] and see("From 2026-11-12 23:50 to 2026-11-13 00:20, 13 of 977 requests failed.") == []
    assert see("From 00:05 to 00:20, 13 of 977 requests failed.")


def test_a_day_that_does_not_exist_in_a_log_line_stops_nothing():
    """Log lines come from outside, so anything may stand in them."""
    odd = receipt("search_logs", value="978 of 2,418 requests failed", notes=["2 times: broken since 2026-99-99 10:00, from 2026-02-30 25:00 to 2026-13-01 09:00"])
    assert wrong("From 14:03 to 14:24, 978 of 2,418 requests failed.", [odd]) == [] and wrong("Since 2026-02-30 14:10, 978 of 2,418 requests failed.", [odd])


def test_an_old_alarm_receipt_does_not_say_when_it_rang_so_nothing_is_claimed():
    old = receipt("list_alarms", "14:03", "14:03", asked={}, notes=["Alarm 1, 14:03, checkout, P1: failing"])
    assert wrong("At 14:03, an alarm went off.", [old]) == []
