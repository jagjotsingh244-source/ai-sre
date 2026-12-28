"""One customer's request from start to end, through every service, with its trace if there is one."""

import pytest

from aisre.foundation.refused import Refused
from tests.step6.practice import desk


def follow(name, **asked):
    return desk(name).measure("?", "follow_request", **asked)


def test_a_failed_payment_of_inc_002_shows_both_tries_of_about_300_ms():
    receipt = follow("INC-002", service="payment", start="2026-09-16T13:31:00+00:00")
    text = "\n".join(receipt.notes)
    assert "attempt 1" in text and "attempt 2" in text and "300.1 ms" in text and "302.5 ms" in text
    assert receipt.value.startswith("POST /checkout failed with 500 after 662 ms")


def test_whats_normal_is_a_good_request_to_the_same_page_from_before():
    receipt = follow("INC-002", service="payment", start="2026-09-16T13:31:00+00:00")
    assert receipt.normal.startswith("POST /checkout took ") and "13:01:48" in receipt.normal


def test_it_goes_through_every_service():
    receipt = follow("INC-002", service="payment", request="req_03dd37698044")
    assert set(receipt.sources) == {"checkout", "payment"} and len(receipt.lines) == 3
    assert any("attempt 1/2" in note for note in receipt.notes) and any("No trace" in note for note in receipt.notes)


def test_without_any_trace_file_the_lines_are_enough():
    receipt = follow("INC-013", service="checkout", request="req_324262323695")
    assert any("order placed" in note for note in receipt.notes) and receipt.normal is None


def test_personal_data_is_hidden():
    """One customer's request holds the most."""
    here = desk("INC-013")
    receipt = here.measure("?", "follow_request", service="checkout", request="req_324262323695")
    text = receipt.model_dump_json() + str(here.lines(receipt))
    assert "[email]" in text and "[card]" in text and "@" not in text and "4242" not in text


def test_when_nothing_fails_it_says_so():
    receipt = follow("INC-013", service="payment")
    assert "didn't fail" in " ".join(receipt.notes)


@pytest.mark.parametrize("asked, why", [({"service": "checkout", "request": "req_000000000000"}, "No log line"), ({"service": "nonsense"}, "isn't known")])
def test_what_does_not_exist_is_refused(asked, why):
    with pytest.raises(Refused, match=why):
        follow("INC-002", **asked)


def test_it_measures_the_same_again():
    here = desk("INC-004")
    assert here.again(here.measure("?", "follow_request", service="checkout")) == "same"
