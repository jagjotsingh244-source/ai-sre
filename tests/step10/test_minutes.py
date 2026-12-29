"""Count every minute, and the alarm's two rules."""

from datetime import UTC, datetime

import pytest

from aisre.foundation.forms import Alarm
from aisre.shop.minutes import MINUTE, Tally, as_line, rings

NOON = datetime(2026, 12, 29, 12, 0, tzinfo=UTC)


def test_a_minute_is_counted_and_an_empty_one_is_missing():
    tally = Tally()
    for ms, status in ((100, 201), (200, 201), (900, 500), (50, 0)):
        tally.add(NOON.replace(second=30), "checkout", status, ms)
        tally.add_checkout(NOON.replace(second=30), status == 201, ms)
    services, checkouts = tally.close(NOON)
    assert services["checkout"] == {"requests": 4, "errors": 2, "client_errors": 0, "error_rate": 0.5, "p50_ms": 150, "p99_ms": 900}
    assert checkouts == {"checkouts": 4, "failures": 2, "middle_ms": 150}
    assert tally.close(NOON + MINUTE) == ({}, {})  # missing, not 0
    assert as_line(NOON, "checkout", services["checkout"], 50, None) == "2026-12-29T12:00:00Z,checkout,4,2,0,0.5,150,900,50,,,"


def _shares(*shares, service="checkout"):
    return {(NOON + place * MINUTE, service): share for place, share in enumerate(shares) if share is not None}


@pytest.mark.parametrize("shares, rule", [
    ((0, 0, 0.9), None),  # one bad minute
    ((0, 0.6, 0.6), "CheckoutErrorRateCritical"),
    ((0.6, None, 0.6), None),  # a missing minute breaks the row
    ((0.6, 0.5), None),  # over 50%, not at 50%
    ((0.06,) * 5, None),
    ((0.06,) * 6, "CheckoutErrorRateHigh"),
    ((0.06, 0.06, 0.06, 0.05, 0.06, 0.06, 0.06), None),
])
def test_when_it_rings(shares, rule):
    alarm = rings(_shares(*shares), NOON + (len(shares) - 1) * MINUTE, "INC-900")
    assert (alarm and alarm["alerts"][0]["rule"]) == rule


def test_the_alarm_has_the_form_that_a_case_needs():
    alarm = Alarm.model_validate(rings(_shares(0.7, 0.8, service="notifications"), NOON + MINUTE, "INC-900"))
    assert alarm.of_our_shop and alarm.alerts[0].symptom == "email job failure rate above 50% for 2 minutes"
    assert (alarm.alerts[0].started_at, alarm.alerts[0].fired_at, alarm.alerts[0].severity) == (NOON, NOON + 2 * MINUTE, "P3")
