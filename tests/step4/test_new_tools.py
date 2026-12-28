"""The tools the AI may pick from, each as a receipt. Its details are in the receipt, because the judge sees nothing else."""

import pytest

from aisre.foundation.refused import Refused
from tests.step2.practice import SETTINGS
from tests.step3.practice import CHECKOUT_ERRORS, receipts


def test_searched_lines_are_in_the_receipt_with_whats_normal():
    desk = receipts("INC-010")
    receipt = desk.measure("?", "search_logs", service="checkout", start=CHECKOUT_ERRORS["start"], end=CHECKOUT_ERRORS["end"], level="error", words="database connection")
    assert receipt.value.startswith("978 ") and receipt.normal.startswith("0 lines")
    assert any("timed out" in note and "logs.jsonl:" in note for note in receipt.notes)
    assert len(receipt.lines) == 30


def test_zero_lines_says_where_it_looked():
    receipt = receipts("INC-010").measure("?", "search_logs", service="checkout", words="nothing-says-this")
    assert receipt.value == "0 lines" and any(note.startswith("0 lines. Looked at") for note in receipt.notes)


def test_a_number_minute_by_minute_and_the_old_receipts_stay_as_they_were():
    desk = receipts("INC-010")
    assert not any("Minute by minute" in note for note in desk.measure("?", "read_number", **CHECKOUT_ERRORS).notes)
    [each] = [note for note in desk.measure("?", "read_number", **CHECKOUT_ERRORS, details=True).notes if "Minute by minute" in note]
    assert "14:03 " in each and "14:24 " in each


def test_groups_in_detail_show_the_warnings_too():
    receipt = receipts("INC-010").measure("?", "group_logs", service="postgres", details=True)
    assert any(" times, " in note and "logs.jsonl:" in note for note in receipt.notes)


def test_one_change_with_its_lines():
    receipt = receipts("INC-010").measure("?", "read_change", change="c6611ad")
    assert receipt.lines == [] and any("config/pinecart.toml:" in note for note in receipt.notes)
    assert any("50 to 5" in note for note in receipt.notes)


@pytest.mark.parametrize("incident,change,value", [("INC-010", "c6611ad", "can reach"), ("INC-004", "f9aa74f", "no path"), ("INC-007", "1b1b994", "no path")])
def test_can_it_reach_what_fails(incident, change, value):
    receipt = receipts(incident).measure("?", "can_reach", change=change)
    assert receipt.value == value and len(receipt.notes) > 1


@pytest.mark.parametrize("tool,asked", [
    ("search_logs", {"service": "checkout", "words": "database"}), ("read_change", {"change": "c6611ad"}), ("can_reach", {"change": "c6611ad"}),
    ("group_logs", {"service": "postgres", "details": True}),
])
def test_each_one_measures_the_same_again(tool, asked):
    desk = receipts("INC-010")
    assert desk.again(desk.measure("?", tool, **asked)) == "same"


def test_a_later_version_is_refused():
    with pytest.raises(Refused):
        receipts("INC-001").measure("?", "read_change", change="c6611ad")


def test_a_time_can_be_written_short_or_long():
    records = receipts("INC-010").records
    assert records.time("14:03") == records.time("2026-11-12 14:03") == records.time("2026-11-12T14:03:00Z") == records.time("2026-11-12T14:03:00+00:00")
    with pytest.raises(Refused, match="HH:MM"):
        records.time("quarter past")
    assert SETTINGS.minutes_before == 30


@pytest.mark.parametrize(("incident", "change"), [("INC-001", "3d6a355a"), ("INC-013", "90854f39")])
def test_a_change_with_an_empty_line_in_it_measures_the_same_twice(incident, change):
    """An empty changed line ends in a space. The form cut it off the first time and not the second, so the proof was thrown out."""
    receipt = receipts(incident).measure("?", "read_change", change=change)
    assert any(note.endswith(" +") for note in receipt.notes)
