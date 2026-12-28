"""Promise 1: it never blames an innocent change, no matter how new it is or how sure the AI is."""

import pytest

from tests.step5.practice import idea, run
from tests.step6.practice import NOTHING_PICKED, answer


@pytest.mark.parametrize("name, innocent", [("INC-004", "f9aa74f"), ("INC-007", "1b1b994"), ("INC-013", "68541c1")])
def test_an_innocent_change_is_never_blamed(store, settings, name, innocent):
    bad = answer(idea("The newest change did it", change=innocent, receipts_for=[2, 3, 4]))
    run(store, settings, bad, bad, name=name, rounds=NOTHING_PICKED)
    [cause], [report] = store.causes(1), store.reports(1)
    assert store.case(1).state == "checks failed" and cause.certainty == "ruled out" and "can't reach what fails" in str(report.crossed_out)
    assert report.first_action.kind == "call someone"


@pytest.mark.parametrize("name, guilty, innocent", [("INC-007", "cd8df66", "1b1b994"), ("INC-013", "90854f3", "68541c1")])
def test_the_guilty_one_next_to_it_is_not_cleared(store, settings, name, guilty, innocent):
    right = answer(idea("The older change did it", change=guilty, receipts_for=[2, 3, 4]), idea("The newest change did it", change=innocent, receipts_for=[4]))
    run(store, settings, right, right, name=name, rounds=NOTHING_PICKED)
    first, second = store.causes(1)
    assert first.certainty != "ruled out" and second.certainty == "ruled out" and store.case(1).state != "checks failed"
