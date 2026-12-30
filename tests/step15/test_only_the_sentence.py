"""A real number next to the wrong minutes: the judge hears it and tries once more. If it's still wrong, only that sentence is crossed out and the cause stands."""

import pytest

from aisre.dashboard.terminal import answer_lines
from aisre.proof.fake_ai import down
from aisre.timeline.saved import whole
from tests.step4.practice import kinds
from tests.step5.practice import idea, run, said, verdict
from tests.step6.practice import NOTHING_PICKED, answer, shown
from tests.step6.test_one_more_try import judged

BAD = "From 14:03 to 14:09, 978 of 2,418 checkout requests failed."  # 14:09 is on R4. A time on no receipt fails the whole answer, as before
WHY = "978 of 2,418 is the number for 14:03 to 14:24, not for 14:03 to 14:09"
MISPLACED = verdict(how_bad=[said("978 of 2,418 checkout requests failed.", 2), said(BAD, 2, 4)])


def test_the_judge_hears_it_in_plain_words_and_corrects_it(store, settings):
    ai = run(store, settings, MISPLACED, verdict())
    assert len(judged(ai)) == 2 and WHY in judged(ai)[1].text and "one more try" in kinds(store)
    assert store.case(1).state == "cause found" and not store.reports(1)[0].crossed_out


def test_still_wrong_then_only_the_sentence_goes_and_the_cause_stands(store, settings):
    run(store, settings, MISPLACED, MISPLACED)
    [report], first = store.reports(1), store.causes(1)[0]
    assert store.case(1).state == "cause found" and first.certainty == "proven" and report.first_action.kind == "go back"
    assert [(one.text, one.why) for one in report.crossed_out] == [(BAD, WHY)]
    assert [one.text for one in report.how_bad] == ["978 of 2,418 checkout requests failed."]
    assert "1 sentence has a real number next to the wrong minutes or name" in shown(store) and "claims hold: their" not in shown(store)


def test_the_terminal_shows_it_too(store, settings):
    run(store, settings, MISPLACED, MISPLACED)
    told = "\n".join(answer_lines(whole(store, 1)))
    assert "Crossed out" in told and f"- {BAD} {WHY}." in told and "Don't act on this answer" not in told


def test_in_the_sentence_of_the_cause_it_is_the_whole_answer(store, settings):
    bad = verdict(causes=[idea("A new version broke 978 of 2,418 checkout requests from 14:03 to 14:09", receipts_for=[2, 3, 4, 6])])
    run(store, settings, bad, bad)
    assert store.case(1).state == "checks failed" and WHY in str(store.reports(1)[0].crossed_out)


def test_what_explains_a_doubt_away_carries_the_cause_so_it_counts_the_same(store, settings):
    bad = verdict(causes=[idea(receipts_against=[2], explained=[said(BAD, 2, 4) | {"explains": 2}])])
    run(store, settings, bad, bad)
    assert store.case(1).state == "checks failed" and WHY in str(store.reports(1)[0].crossed_out)


def test_a_false_number_still_fails_everything(store, settings):
    bad = verdict(how_bad=[said("979 of 2,418 checkout requests failed.", 2), said(BAD, 2, 4)])
    ai = run(store, settings, bad, bad)
    assert store.case(1).state == "checks failed" and all(why in judged(ai)[1].text for why in ("979", WHY))
    assert {one.text for one in store.reports(1)[0].crossed_out} >= {"979 of 2,418 checkout requests failed.", BAD}


@pytest.mark.parametrize("second", [
    down(403), verdict(happened=[said("At 14:07:01 a new version went live.", 4)]), verdict(causes=[idea("A new version cut the connections", receipts_for=[4])])], ids=["no answer", "a false time", "too little proof"])
def test_a_second_answer_that_fails_or_never_comes_does_not_replace_a_cause_that_holds(store, settings, second):
    run(store, settings, MISPLACED, second)
    assert store.case(1).state == "cause found" and [one.text for one in store.reports(1)[0].crossed_out] == [BAD]


def test_if_the_judge_then_says_it_cannot_tell_that_counts(store, settings):
    run(store, settings, MISPLACED, verdict(tie=True))
    assert store.case(1).state == "can't tell"


def test_a_crossed_out_sentence_clears_no_change(store, settings):
    """The answer blames nobody and says why the new version is innocent. If that sentence falls, nobody has cleared the version."""
    cause = idea("The card company stopped answering", family="dependency down", change=None, receipts_for=[2, 3])
    told = lambda minutes: answer(cause, action="call someone", not_the_cause=[said(f"Change 9667caa isn't it: {minutes}, 398 of 628 requests failed.", 2, 4)])
    run(store, settings, told("from 13:30 to 13:33"), told("from 13:30 to 13:33"), name="INC-002", rounds=NOTHING_PICKED)
    assert store.case(1).state == "can't tell" and "9667caa" in str(store.reports(1)[0].missing)
