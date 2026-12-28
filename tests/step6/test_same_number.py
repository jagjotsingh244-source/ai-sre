"""Every receipt is measured again, and every number in the text stands on one of its receipts."""

from datetime import UTC, datetime

import pytest

from aisre.check.same_number import SameNumber, not_on_them
from aisre.foundation.forms import Receipt
from aisre.receipts import make
from tests.step5.practice import run, verdict
from tests.step6.practice import desk

AT = datetime(2026, 11, 12, 14, 3, tzinfo=UTC)


def receipt(number=1, **more):
    return Receipt(**{"number": number, "case": 1, "run": 1, "tool": "read_number", "question": "How many requests fail?", "sources": ["checkout"], "fields": ["errors"],
                      "value": "978 of 2,418 requests failed", "normal": "0 of 3,375 requests failed, 13:30 to 14:01", "file": "metrics.csv", "lines": [235], "data_from": AT,
                      "data_to": AT.replace(minute=24), "read_at": AT, "notes": ["Version c6611ad5 went live at 2026-11-12 14:02:13, 48 seconds before it started",
                                                                                "timed out after 3000 ms", "db.pools.checkout: 50 to 5", "The highest was 0.404"]} | more)


@pytest.mark.parametrize("text", [
    "978 of 2,418 requests failed.", "978 of the 2418 requests failed.", "4 in 10 failed.", "About 40% failed.", "40.4% failed.",
    "It was cut from 50 to 5.", "At 14:02:13 on 12 November 2026 version c6611ad went live.", "At 14:02 it went live, 48 seconds earlier.",
    "It waits 3 seconds.", "It waits 3000ms.", "From 14:03 to 14:24 it failed.", "On web-2 a 5xx came back, see R7.", "Half of them failed.", "The pool has a limit of 5.",
])
def test_numbers_that_are_on_the_receipt(text):
    assert not_on_them(text, [receipt()]) == []


@pytest.mark.parametrize("text, wrong", [
    ("979 of 2,418 requests failed.", ["979 of 2,418", "979"]), ("978 of 3,375 requests failed.", ["978 of 3,375"]), ("5 in 10 failed.", ["10"]), ("45% failed.", ["45"]),
    ("At 14:07:01 it went live.", ["14:07:01"]), ("It was cut from 60 to 5.", ["60"]), ("On 13 November it broke.", ["the 13. November"]),
    ("Version 911fd80b went live.", ["version 911fd80b"]), ("It waits 4 seconds.", ["4"]),
])
def test_numbers_that_are_not(text, wrong):
    assert set(not_on_them(text, [receipt()])) & set(wrong), not_on_them(text, [receipt()])


def test_a_number_at_the_start_of_a_line_counts():
    # In the first real run "6 lines" and "14 times" were refused, though both stood on the receipt
    lines = receipt(value="4 lines", normal="6 lines, 02:40 to 03:12", notes=["277 times, checkout error", "14 times, synthetics warn"])
    assert not_on_them("It was 4 lines, and 6 before. The probe failed 14 times.", [lines]) == []
    assert not_on_them("The probe failed 15 times.", [lines]) == ["15"]


def test_two_lines_of_a_receipt_do_not_make_one_share():
    assert not_on_them("7 of 9 failed.", [receipt(value=None, normal=None, notes=["it failed 7", "of 9 pages"])]) == []  # both numbers are there
    assert not_on_them("8 in 10 failed.", [receipt(value=None, normal=None, notes=["it failed 8 in", "10 pages"])]) == []
    assert not_on_them("80% failed.", [receipt(value=None, normal=None, notes=["it failed 8 of", "10 pages"])]) == ["80"]


def test_p99_may_be_explained_as_the_slowest_1_percent():
    slow = receipt(question="What was p99_ms of checkout?", value=5582.0, normal="500 to 1051")
    assert not_on_them("The slowest 1 percent of requests jumped to 5582 ms, 99% were faster.", [slow]) == []
    assert not_on_them("The slowest 2 percent of requests jumped to 5582 ms.", [slow]) == ["2"]


def test_one_changed_number_on_a_receipt_is_caught():
    here = desk("INC-010")
    real = here.measure("How many fail?", "read_number", service="checkout", number="errors", start="2026-11-12T14:03:00+00:00", end="2026-11-12T14:24:00+00:00")
    assert SameNumber(here, [real]).problem("978 of 2,418 failed.", [1]) is None
    changed = real.model_copy(update={"value": "979 of 2,418 requests failed"})
    assert "didn't give the same number" in SameNumber(here, [changed]).problem("979 of 2,418 failed.", [1])


def test_it_asks_exactly_the_same_question_and_opens_the_files_again(monkeypatch):
    here, asked = desk("INC-010"), []
    real = here.measure("How many fail?", "read_number", service="checkout", number="errors", start="2026-11-12T14:03:00+00:00", end="2026-11-12T14:24:00+00:00")
    tool = make.TOOLS["read_number"]
    monkeypatch.setitem(make.TOOLS, "read_number", lambda opened, **what: asked.append((opened, what)) or tool(opened, **what))
    same = SameNumber(here, [real])
    assert same.same(1) and same.same(1)
    [(opened, what)] = asked  # once is enough
    assert opened is not here and opened.records is not here.records and what["number"] == "errors" and what["service"] == "checkout"


def test_a_number_that_changed_meanwhile_fails_the_whole_answer(store, settings, monkeypatch):
    tool, times = make.TOOLS["read_number"], []

    def later_different(*one, **more):
        times.append(1)
        found = tool(*one, **more)
        return found if len(times) <= 2 else found._replace(value="900 of 2,418 requests failed")  # 2: when the receipt is made
    monkeypatch.setitem(make.TOOLS, "read_number", later_different)
    run(store, settings, verdict(), verdict())
    assert store.case(1).state == "checks failed" and "R2 didn't give the same number" in str(store.reports(1)[0].crossed_out)
