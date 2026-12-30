"""A receipt may cover only some of the minutes that a sentence names, and the sentence can still be true. So before it's refused, the named minutes are measured."""

import pytest

from aisre.check.same_number import SameNumber
from tests.step6.practice import desk


@pytest.fixture(scope="module")
def check():
    here = desk("INC-010")
    pool = here.measure("How many connections are in use?", "read_number", service="checkout", number="pool_in_use", start="2026-11-12T13:55:00+00:00", end="2026-11-12T14:15:00+00:00")
    failed = here.measure("How many failed?", "read_number", service="checkout", number="errors", start="2026-11-12T14:03:00+00:00", end="2026-11-12T14:15:00+00:00")
    return SameNumber(here, [pool, failed]), pool, failed


@pytest.mark.parametrize("text", [
    "From 14:02 onwards, checkout never had more than 5 connections in use.",  # the receipt ends at 14:15, the records at 14:25. It stays at 5
    "Between 14:02 and 14:20, checkout never had more than 5 connections in use.",
])
def test_true_beyond_its_receipt(check, text):
    same, pool, _ = check
    assert same.misplaced(text, [pool.number]) is None


@pytest.mark.parametrize("text", [
    "From 14:02 onwards, checkout had up to 13 connections in use.",  # 13 was before
    "Between 14:02 and 14:20, checkout had up to 13 connections in use.",
])
def test_not_true_there(check, text):
    same, pool, _ = check
    assert "13 was measured from 13:55 to 14:15" in same.misplaced(text, [pool.number])


def test_a_share_is_counted_again_for_the_named_minutes(check):
    same, _, failed = check
    share = failed.value.removesuffix(" requests failed")
    assert same.misplaced(f"From 14:03 to 14:15, {share} requests failed.", [failed.number]) is None
    assert f"{share} is the number for 14:03 to 14:15, not for 14:03 to 14:20" in same.misplaced(f"From 14:03 to 14:20, {share} requests failed.", [failed.number])


def test_if_it_cannot_be_measured_the_sentence_falls(check, monkeypatch):
    """Couldn't be done is no yes."""
    same, pool, _ = check
    monkeypatch.setattr(same, "_there", lambda receipt, span: None)
    assert same.misplaced("From 14:02 onwards, checkout never had more than 5 connections in use.", [pool.number])


def test_looking_leaves_no_gap_in_the_numbers_of_the_receipts(check):
    same, pool, _ = check
    before = same._desk._next
    same.misplaced("From 14:02 onwards, checkout never had more than 5 connections in use.", [pool.number])
    assert same._desk._next == before
