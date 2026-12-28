"""Promise 2: if it can't know, it says "can't tell", also when the AI thinks that it knows."""

import pytest

from tests.step5.practice import idea, run
from tests.step6.practice import BAD, NOTHING_PICKED, answer


@pytest.mark.parametrize("judged", [answer(), BAD["is it enough proof"].judged, answer(idea("Checkout ran out of connections", change=None, receipts_for=[1, 2, 3, 4]), action="go back")])
def test_inc_003_ends_with_cant_tell_and_the_missing_minutes(store, settings, judged):
    run(store, settings, judged, judged, name="INC-003", rounds=NOTHING_PICKED)
    [report] = store.reports(1)
    assert "2026-09-23 03:12 to 03:40" in str(report.missing) and "18 of the 18 bad minutes" in str(report.missing)
    assert report.first_action.kind == "call someone" and report.call and not any(one.certainty == "proven" for one in store.causes(1))
    assert store.case(1).state == ("checks failed" if judged["action"] == "go back" and judged["causes"] else "can't tell")
