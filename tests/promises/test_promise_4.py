"""Promise 4: every claim has a receipt."""

import pytest

from aisre.check.receipts_real import check
from aisre.judge.weigh import Verdict
from tests.step5.practice import everything, idea, run, said, verdict


@pytest.mark.parametrize("bad,why", [
    ({"how_bad": [said("Every second customer left.", 99)]}, "R99"),
    ({"how_bad": [said("Every second customer left.")]}, "no receipt"),
    ({"how_bad": [said("Every second customer left, see R42.", 2)]}, "R42"),
    ({"causes": [idea("Every second customer left.", receipts_for=[3, 99])]}, "R99"),
    ({"causes": [idea("Every second customer left.", receipts_for=[])]}, "no receipt"),
])
def test_an_invented_receipt_or_none_at_all_is_refused(store, settings, bad, why):
    run(store, settings, verdict(**bad))
    assert store.case(1).state == "checks failed"
    [report] = store.reports(1)
    [crossed] = [one for one in report.crossed_out if one.text.startswith("Every second")]
    assert why in crossed.why
    assert "Every second" not in str(everything(report))  # only checked claims get in
    assert report.first_action.kind == "call someone"
    assert "go back" in str(report.crossed_out)  # and nothing is hidden


def test_a_receipt_of_another_case_or_a_later_run_is_refused(store, settings):
    run(store, settings, verdict())
    run(store, settings, verdict(causes=[]), name="INC-007")
    mine, theirs, steps = store.receipts(1), store.receipts(2), store.steps(1)
    judged = Verdict.model_validate(verdict())
    assert not check(judged, mine, steps, 1, 1).crossed_out
    assert check(judged, theirs, steps, 1, 1).crossed_out
    assert check(judged, [one.model_copy(update={"run": 2}) for one in mine], steps, 1, 1).crossed_out
    assert not check(judged, mine, steps, 1, 2).crossed_out  # a stopped case goes on with what it has
    assert check(judged, mine, [step for step in steps if step.receipt != 2], 1, 1).crossed_out  # no tool made it
