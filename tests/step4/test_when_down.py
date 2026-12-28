"""When the AI is down: 80 seconds a call, 3 tries, and only the door tries again."""

import time

import pytest

from aisre.gateway import door
from aisre.gateway.door import AIDown, LimitReached
from aisre.proof.fake_ai import FakeAI, broken, down, good, slow
from tests.step4.practice import ask, kinds, quick, run


def test_it_waits_2_and_then_4_seconds(store, settings, monkeypatch):
    waited = []
    monkeypatch.setattr(door, "wait", waited.append)
    assert ask(store, settings, FakeAI([down(), down(429), good({"word": "a"})])).word == "a"
    assert waited == [2, 4]


def test_the_waiting_is_part_of_the_seconds(store, settings):
    ask(store, settings.model_copy(update={"ai_waits_seconds": (0.3, 0.3)}), FakeAI([down(), good({"word": "a"})]))
    assert store.case(1).seconds >= 0.3


def test_after_exactly_3_tries_it_stops(store, settings):
    ai = FakeAI([down()] * 9)
    with pytest.raises(AIDown, match="The AI didn't answer, so there's no cause"):
        ask(store, quick(settings), ai)
    assert len(ai.questions) == 3 and kinds(store) == ["no answer"] * 3


def test_broken_and_no_answer_together_are_still_3_tries(store, settings):
    ai = FakeAI([down(), broken(), down(), good({"word": "never"})])
    with pytest.raises(AIDown):
        ask(store, quick(settings), ai)
    assert len(ai.questions) == 3


def test_a_door_that_is_locked_is_not_tried_again(store, settings):
    ai = FakeAI([down(403)] * 3)
    with pytest.raises(AIDown):
        ask(store, quick(settings), ai)
    assert len(ai.questions) == 1


def test_a_slow_answer_is_cut_off_and_counted_at_the_most_it_could_cost(store, settings):
    began = time.monotonic()
    with pytest.raises(AIDown):
        ask(store, quick(settings, ai_call_seconds=0.1, ai_tries=1), FakeAI([slow(5)]))
    assert time.monotonic() - began < 2
    [step] = store.steps(1)
    assert step.usd > 0.05 and "0.1 seconds" in step.text


def test_a_call_never_takes_longer_than_the_case_has_left(store, settings):
    began = time.monotonic()
    with pytest.raises(LimitReached, match="time"):
        ask(store, quick(settings), FakeAI([slow(5)]), seconds=0.2)
    assert time.monotonic() - began < 2


def test_waiting_for_the_next_try_uses_up_the_time_too(store, settings):
    ai = FakeAI([down()] * 3)
    with pytest.raises(LimitReached, match="time"):
        ask(store, settings, ai, seconds=1)  # the first wait alone is 2 seconds
    assert len(ai.questions) == 1


def test_try_again_goes_on_with_the_same_number_and_the_old_steps(store, settings):
    number = run(store, quick(settings), FakeAI([down()] * 3))
    before = store.steps(number)
    assert store.case(number).state == "stopped" and len(store.receipts(number)) == 5
    assert "The AI didn't answer" in before[-1].text
    ai = FakeAI([good({"favourite": None, "tests": [], "done": True})])
    assert run(store, quick(settings), ai) == number
    after = store.steps(number)
    assert after[:len(before)] == before
    assert [step.kind for step in after[len(before):]] == ["started again", "asked the AI", "investigated"]
