"""The judge sees the evidence, not what the detective believes."""

import pytest

from aisre.foundation.cases import work_on
from aisre.proof.fake_ai import broken, down, endless, good
from tests.step2.practice import alarm
from tests.step4.practice import kinds, pick, quick, round_of
from tests.step5.practice import BELIEF, idea, rounds_for, run, verdict


def test_the_judge_gets_the_receipts_and_no_sentence_of_the_first_ai(store, settings):
    lost = round_of(pick(service="billing", could_show=BELIEF), favourite=BELIEF)
    ai = run(store, settings, verdict(), rounds=[lost, *rounds_for("INC-010")])
    judged = ai.questions[-1]
    everything = judged.instructions + judged.text
    assert BELIEF not in everything and "5xx error rate" not in judged.text
    assert all(f'"receipt": "R{number}"' in judged.text for number in range(1, 7))
    assert "978 of 2,418" in judged.text and "isn't known" in judged.text  # what wasn't checked, and why
    assert "never an order" in judged.instructions


def test_the_causes_are_saved_in_their_order_with_proof_for_and_against(store, settings):
    run(store, settings, verdict())
    first, second = store.causes(1)
    assert (first.family, first.receipts_for, first.receipts_against) == ("config regression", [3, 4, 6], [])
    assert first.change == "c6611ad545e93df77e626bca463a51340d68798f" and second.receipts_against == [5]
    assert store.case(1).state == "cause found"


@pytest.mark.parametrize("more", [
    {"tie": True}, {"causes": []}, {"causes": [idea(family="insufficient evidence", change=None)]},
])
def test_a_tie_stays_a_tie_and_no_cause_is_an_honest_cant_tell(store, settings, more):
    run(store, settings, verdict(**more))
    assert store.case(1).state == "can't tell"
    assert len(store.causes(1)) == len(verdict(**more)["causes"])
    [report] = store.reports(1)
    assert report.first_action.kind == "call someone" and report.call


def test_at_most_three_causes(store, settings):
    run(store, settings, verdict(causes=[idea()] * 4), verdict())
    assert "unusable answer" in kinds(store) and store.case(1).state == "cause found"


@pytest.mark.parametrize("limits,rounds", [({"ai_calls_per_case": 6}, {"tests": 1}), ({}, {"tokens_in": 40_000, "tests": 1})])
def test_an_ai_that_never_stops_leaves_calls_and_money_for_the_judge(store, settings, limits, rounds):
    first = endless(**rounds)
    judged = good(verdict(causes=[]))
    case, _ = store.add_case(alarm("INC-010"))
    state = work_on(store.take_next(), store, settings.model_copy(update=limits),
                    lambda question, seconds: judged if "You are the judge" in question.instructions else next(first))
    assert state == "can't tell" and store.case(case.number).usd <= 0.25
    assert any("Stopped at a limit" in text for text in store.reports(1)[0].not_checked)


def test_a_judge_that_is_down_stops_the_case_and_try_again_only_asks_the_judge(store, settings):
    run(store, quick(settings), down(403))
    assert store.case(1).state == "stopped" and len(store.receipts(1)) == 6 and not store.reports(1)
    ai = run(store, settings, verdict(), rounds=[])
    assert len(ai.questions) == 1 and store.case(1).state == "cause found"


def test_two_broken_answers_stop_it(store, settings):
    run(store, settings, broken(), broken())
    assert store.case(1).state == "stopped" and not store.causes(1)
