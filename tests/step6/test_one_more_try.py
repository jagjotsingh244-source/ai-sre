"""If a check fails, the judge hears which one and tries once more. Then it says "checks failed", and nothing is hidden."""

import pytest

from aisre.proof.fake_ai import down
from tests.step4.practice import kinds, quick
from tests.step5.practice import idea, run, said
from tests.step6.practice import BAD, NOTHING_PICKED, answer, shown, try_bad

GOOD = answer(idea("The card company is down", family="dependency down", change=None, receipts_for=[2, 3]), action="wait for the vendor", vendor="CardProc")
BLAMES = BAD["can it be to blame"].judged


def judged(ai):
    return [one for one in ai.questions if "You are the judge" in one.instructions]


def test_the_second_answer_counts_and_the_first_mistake_stays_visible(store, settings):
    ai = run(store, settings, BLAMES, GOOD, name="INC-004", rounds=NOTHING_PICKED)
    [report] = store.reports(1)
    assert store.case(1).state == "cause found" and report.first_action.kind == "wait for the vendor" and not report.crossed_out
    assert [one.sentence for one in store.causes(1)] == ["The card company is down"]
    assert "one more try" in kinds(store) and "can't reach what fails" in shown(store)
    first, second = judged(ai)
    assert "YOUR FIRST ANSWER" not in first.text and "broke card payments" in second.text and "WHAT THE CHECKS FOUND" in second.text
    assert first.instructions == second.instructions


def test_there_is_never_a_third_try(store, settings):
    ai = run(store, settings, BLAMES, BLAMES, GOOD, name="INC-004", rounds=NOTHING_PICKED)
    assert len(judged(ai)) == 2 and store.case(1).state == "checks failed"


def test_an_honest_cant_tell_is_not_sent_back(store, settings):
    ai = run(store, settings, answer(), name="INC-003", rounds=NOTHING_PICKED)
    assert len(judged(ai)) == 1 and store.case(1).state == "can't tell"


# One call for investigating and one for judging. Or money for the same two
@pytest.mark.parametrize("limits, second", [({"ai_calls_per_case": 2, "judge_calls": 1}, []), ({"usd_per_case": 0.021, "judge_usd": 0.009}, []), ({}, [down(403)])])
def test_without_calls_or_money_or_an_ai_the_first_answer_stays_with_what_is_wrong(store, settings, limits, second):
    ai = run(store, quick(settings, **limits), BLAMES, *second, name="INC-004", rounds=NOTHING_PICKED)
    assert store.case(1).state == "checks failed" and "can't reach what fails" in str(store.reports(1)[0].crossed_out)
    assert any("There was no second try" in (step.text or "") for step in store.steps(1)) and len(judged(ai)) <= 2


def test_everything_wrong_is_told_at_once(store, settings):
    bad = BLAMES | {"how_bad": [said("777 requests failed.", 2)], "action": "switch off", "switch": "flags.nothing"}
    ai = run(store, settings, bad, bad, name="INC-004", rounds=NOTHING_PICKED)
    assert all(why in judged(ai)[1].text for why in ("777 isn't on R2", "can't reach what fails", "no switch called flags.nothing"))


@pytest.mark.parametrize("name", BAD)
def test_a_good_second_answer_is_not_punished_for_the_first(store, settings, tmp_path, name):
    try_bad(name, store, settings, tmp_path, BAD[name].judged, answer())
    assert store.case(1).state == "can't tell" and not store.reports(1)[0].crossed_out
