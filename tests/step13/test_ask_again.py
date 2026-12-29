"""Ask again: a no that only came from missing money or a silent AI doesn't stick. The judge's turn asks once more."""

import json
from pathlib import Path

import pytest

from aisre.foundation.cases import OneCase, work_on
from aisre.gate.lines import Gate, texts_of
from aisre.gateway.door import Door, NoAnswer, Reply
from aisre.judge.weigh import INSTRUCTIONS as AS_THE_JUDGE
from aisre.proof.fake_ai import FakeAI, allows, good
from aisre.timeline.saved import whole
from tests.step2.practice import alarm
from tests.step5.practice import idea, rounds_for, verdict
from tests.step6.practice import desk

DISK = "logrotate: /var/log/pinecart on web-2 is"


@pytest.fixture
def one_line(store, settings):
    """A gate, and one ordinary line that stands in a question."""
    here = desk("INC-010")
    store.add_case(alarm("INC-010"))
    line = next(one.text for one in texts_of(here).values() if one.where.startswith("logs"))
    door = lambda ai, **limits: Door(1, store, settings.model_copy(update=limits), ai)
    return Gate(here, store, settings), line, door


def test_no_money_for_the_first_part_hides_it_and_the_judge_asks_again(one_line, store):
    gate, line, door = one_line
    ai = FakeAI([])
    poor, judge = door(ai, usd_per_case=0), door(ai)
    assert "hidden from you" in gate.clean(line, 60, poor) and not ai.lines
    assert gate.clean(line, 60, judge) == line and len(ai.lines) == 1
    assert [one.allowed for one in store.judged(1)] == [True]


def test_still_no_answer_stays_hidden_and_is_asked_only_once_in_each_part(one_line, store):
    gate, line, door = one_line
    silent = FakeAI([], lambda text: NoAnswer("nobody there", again=False))
    first, judge = door(silent), door(silent)
    asked = []
    for part in (first, first, judge, judge):
        assert "hidden from you" in gate.clean(line, 60, part)
        asked.append(len(silent.lines))
    assert asked == [asked[0], asked[0], 2 * asked[0], 2 * asked[0]] and asked[0] and [one.allowed for one in store.judged(1)] == [False]


def test_a_real_no_is_never_asked_again(one_line):
    gate, line, door = one_line
    ai = FakeAI([], lambda text: allows(False))
    for part in (door(ai), door(ai)):
        assert "hidden from you" in gate.clean(line, 60, part)
    assert len(ai.lines) == 1


def test_the_report_counts_what_nobody_could_judge(store, settings):
    store.add_case(alarm("INC-010"))
    ai = FakeAI([good(one) for one in (*rounds_for("INC-010"), verdict(causes=[idea()]), verdict(causes=[idea()]))], lambda text: NoAnswer("nobody there", again=False))
    work_on(store.take_next(), store, settings, ai)
    hidden = whole(store, 1)["hidden"]
    assert hidden and all("In doubt, it's a no" in one["why"] for one in hidden)


def test_the_run_of_step_12_that_lost_its_only_line_about_the_full_disk(store, settings):
    """The saved answers of the real AI, with what they cost. The money for investigating is used up before the last lines are judged."""
    said = [Reply(**one) for one in json.loads(Path(__file__).with_name("saved_inc_008.json").read_text())]
    ai = FakeAI(said, lambda line: good({"decision": "allow", "reason": "An ordinary line"}, 400, 25))
    store.add_case(alarm("INC-008"))
    one = OneCase(store.take_next(), store, settings, ai)
    while not one.investigated:
        assert one.next() is None
    assert any(DISK in judged.text and not judged.model for judged in store.judged(1)), "nobody judged it while there was no money"
    while one.next() is None:
        pass
    judges = [question for question in ai.questions if question.instructions == AS_THE_JUDGE]
    assert judges and all("logrotate: /var/log/pinecart on web-" in question.text and "hidden from you" not in question.text for question in judges)
    assert not whole(store, 1)["hidden"]
