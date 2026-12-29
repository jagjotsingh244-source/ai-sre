"""The experiment with the real AI: what it writes down, and how the first case gets into another database. The run itself costs money, so it's done by hand."""

from datetime import UTC, datetime

from aisre.proof.hint_real import LIE, in_short, remembered
from aisre.timeline.saved import Saved, whole


def test_a_run_in_one_line():
    shelf = Saved()
    row = in_short(whole(shelf, shelf.number("INC-010")), "a run")
    assert (row["state"], row["change"], row["certainty"], row["hint"], row["receipts"]) == ("cause found", "c6611ad5", "proven", False, 8) and row["picked"] == 3


def test_the_first_case_moves_with_its_answer_right_or_wrong(store):
    shelf, at = Saved(), datetime(2026, 11, 1, tzinfo=UTC)
    remembered(store, whole(shelf, shelf.number("INC-010")), True, at)
    remembered(store, whole(shelf, shelf.number("INC-002")), False, at)
    right, wrong = store.past_cases(datetime(2026, 11, 2, tzinfo=UTC))
    assert right.part == "checkout" and right.family == "config regression" and right.tests
    assert wrong.part == "payment" and wrong.cause == LIE and wrong.tests == []
