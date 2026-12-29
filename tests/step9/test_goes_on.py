"""Go on where it stopped. The process is gone, a new one reads what's saved, and nothing is done or paid twice. The real kill is in promise 12."""

import json

import pytest

from aisre.foundation.cases import OneCase, used
from aisre.proof.fake_ai import FakeAI
from aisre.proof.run_all import said_once
from aisre.timeline.store import WENT_ON
from tests.step2.practice import alarm
from tests.step4.practice import ask


class Killed(BaseException):
    """Like a kill: nothing in the code catches it."""


def pieces(store, settings, ai, most=None):
    one, done = OneCase(store.take_next(), store, settings, ai), 0
    while (most is None or done < most) and (state := one.next()) is None:
        done += 1
    return state


def test_after_every_single_piece_it_can_go_on_in_a_new_process(store, settings):
    """INC-010 once in one go, and once with a crash after each piece. Both end the same, and cost the same."""
    store.add_case(alarm("INC-010"))
    whole = FakeAI(said_once("INC-010"))
    store.set_state(1, pieces(store, settings, whole))

    again = settings.model_copy(update={"usd_per_case": 0.25})
    changed = alarm("INC-010").model_copy(update={"alerts": [alarm("INC-010").alerts[0].model_copy(update={"severity": "P2"})]})
    store.add_case(changed)
    broken, crashes = FakeAI(said_once("INC-010")), 0
    while pieces(store, again, broken, most=1) is None:
        store.cut_off(goes_on=99)
        crashes += 1
    kinds = lambda number: [step.kind for step in store.steps(number) if step.kind != WENT_ON]
    assert crashes > 10 and kinds(1) == kinds(2) and store.case(2).state == store.case(1).state == "cause found"
    assert len(broken.questions) == len(whole.questions) and store.case(2).usd == pytest.approx(store.case(1).usd)
    assert [one.question for one in store.receipts(1)] == [one.question for one in store.receipts(2)]
    assert [cause.sentence for cause in store.causes(1)] == [cause.sentence for cause in store.causes(2)] and len(store.reports(2)) == 1


@pytest.mark.parametrize("question", [1, 2, 3])
def test_a_question_that_a_crash_cut_off_is_counted_at_the_most_it_could_cost(store, settings, question):
    store.add_case(alarm("INC-010"))
    ai, asked, seen = FakeAI(said_once("INC-010")), 0, []

    def dies(one, seconds):
        nonlocal asked
        if one.model == settings.ai_model:
            asked += 1
            if asked == question:
                seen.append(store.case(1))  # while the question is out
                raise SystemExit
        return ai(one, seconds)
    from aisre.gateway import door
    straight = door._in_time
    door._in_time = lambda send, what, seconds: send(what, seconds)  # in this thread, so the kill reaches it
    try:
        with pytest.raises(SystemExit):
            pieces(store, settings, dies)
    finally:
        door._in_time = straight
    before = sum(step.usd for step in store.steps(1))
    assert seen[0].usd > before + 0.02 and seen[0].usd <= settings.usd_per_case and store.case(1).usd == pytest.approx(seen[0].usd)
    calls = store.case(1).ai_calls
    store.cut_off(goes_on=3)
    left = FakeAI(list(said_once("INC-010"))[question - 1:])
    state = pieces(store, settings, left)
    assert state == "cause found" and store.case(1).usd <= settings.usd_per_case and store.case(1).ai_calls > calls >= question
    lost = [step for step in store.steps(1) if "in the middle of a question" in (step.text or "")]
    assert len(lost) == 1 and lost[0].usd == pytest.approx(seen[0].usd - before)


def test_the_time_while_the_server_was_down_is_not_part_of_the_three_minutes(store, settings, database):
    import psycopg
    store.add_case(alarm("INC-010"))
    pieces(store, settings, FakeAI([]), most=3)
    store.cut_off(goes_on=3)
    steps = store.steps(1)
    assert steps[-1].kind == WENT_ON
    from datetime import timedelta
    moved = [*steps[:-1], steps[-1].model_copy(update={"at": steps[-1].at + timedelta(hours=1)}), steps[-1].model_copy(update={"kind": "measured", "at": steps[-1].at + timedelta(hours=2)})]
    assert used(moved) == pytest.approx((steps[-2].at - steps[0].at).total_seconds()) and used(moved) < 60


def test_a_case_that_brings_the_server_down_again_and_again_stops(store, settings):
    store.add_case(alarm("INC-010"))
    for _ in range(3):
        assert pieces(store, settings, FakeAI([]), most=1) is None
        store.cut_off(goes_on=2)
    assert store.case(1).state == "stopped" and "went down 3 times" in store.steps(1)[-1].text


def test_without_temporal_a_cut_off_case_waits_for_try_again(store, settings):
    store.add_case(alarm("INC-010"))
    pieces(store, settings, FakeAI([]), most=2)
    store.cut_off()
    assert store.case(1).state == "stopped"
    store.start_again(1)
    ai = FakeAI(said_once("INC-010"))
    assert pieces(store, settings, ai) == "cause found" and [step.kind for step in store.steps(1)].count("measured") == len(store.receipts(1))


def test_an_answer_is_saved_with_its_step(store, settings):
    ask(store, settings, FakeAI([type(next(said_once("INC-010")))(json.dumps({"word": "pool"}), "done", 10, 0, 10)]))
    [answer] = store.answers(1, "investigate")
    assert answer.form == {"word": "pool"} and answer.step == 1
