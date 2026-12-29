"""A hint, never proof: it only says what to measure first. The judge never sees it, and it's older than the alarm."""

from datetime import timedelta

import psycopg
import pytest

from aisre.foundation.cases import OneCase, work_on
from aisre.judge.weigh import INSTRUCTIONS as AS_THE_JUDGE
from aisre.memory.hint import HINT, hint_for
from aisre.memory.right import say
from aisre.proof.fake_ai import FakeAI, good
from aisre.proof.run_all import said_once
from tests.step2.practice import alarm
from tests.step5.practice import rounds_for, verdict
from tests.step13.past import finished, put

FIRED = alarm("INC-010").alerts[0].fired_at


def confirmed(store, days=1, name="INC-902", **said):
    """An old case like INC-010, which the owner answered that many days before INC-010 rang."""
    number = put(store, name)
    say(store, number, **({"right": True} | said), clock=lambda: FIRED - timedelta(days=days))
    return number


def play(store, settings):
    case, _ = store.add_case(alarm("INC-010"))
    ai = FakeAI([good(one) for one in (*rounds_for("INC-010"), verdict())])
    store.set_state(case.number, work_on(store.take_next(), store, settings, ai))
    return case.number, ai


def test_a_case_like_an_old_one_starts_with_a_hint_after_the_five_first_measurements(store, settings):
    old = confirmed(store)
    number, ai = play(store, settings)
    kinds = [step.kind for step in store.steps(number) if step.kind != "judged"]
    assert kinds[:8] == ["case opened", *["measured"] * 5, HINT, "asked the AI"]
    text = next(step.text for step in store.steps(number) if step.kind == HINT)
    assert text.startswith(f"A hint, not proof: case {old} began in the same way. ") and "Checkout broke first" in text
    first = [question for question in ai.questions if question.instructions != AS_THE_JUDGE]
    assert first and all("A HINT FROM A PAST CASE" in question.text for question in first)


def test_the_judge_and_the_receipts_never_hear_of_it(store, settings):
    confirmed(store, right=False, cause="WORDS THAT ONLY THE OWNER SAID")
    number, ai = play(store, settings)
    judges = [question.text for question in ai.questions if question.instructions == AS_THE_JUDGE]
    assert judges and not any("HINT" in text or "past case" in text.lower() or "ONLY THE OWNER" in text for text in judges)
    assert "ONLY THE OWNER" not in str(store.receipts(number)) + str(store.reports(number)) + str(store.causes(number))


def test_no_text_from_the_old_records_is_in_the_hint(store, settings):
    """An outsider could have typed it, and the gate only knows the records of this case."""
    confirmed(store)
    _, ai = play(store, settings)
    hint = ai.questions[0].text.partition("A HINT FROM A PAST CASE")[2].partition("THE RECEIPTS")[0]
    assert hint and "timed out" not in hint and "pool=" not in hint


@pytest.mark.parametrize("days", [0, -1])
def test_what_was_confirmed_after_the_alarm_fired_gives_no_hint(store, settings, days):
    confirmed(store, days)
    number, ai = play(store, settings)
    assert HINT not in [step.kind for step in store.steps(number)] and "HINT" not in ai.questions[0].text


def test_an_old_case_that_is_not_alike_gives_no_hint(store, settings):
    confirmed(store, name="INC-901")
    number, _ = play(store, settings)
    assert HINT not in [step.kind for step in store.steps(number)]


def test_without_a_hint_the_question_is_the_same_as_in_version_2(store, settings):
    _, ai = play(store, settings)
    assert "hint" not in ai.questions[0].text.lower().replace("hints", "")


def test_at_most_three_old_cases_the_newest_first(store):
    from aisre.memory.past import remember
    shelf, given = finished("INC-902"), finished("INC-010").receipts()
    one = remember(shelf.case(), shelf.receipts(), "The cause", shelf.causes()[0], FIRED)
    many = [one.model_copy(update={"case": number, "confirmed_at": FIRED - timedelta(days=number)}) for number in (4, 2, 5, 3)]
    assert hint_for(many, given).cases == [2, 3, 4]


def test_if_the_memory_cannot_be_read_the_case_goes_on_and_says_so(store, settings, database):
    confirmed(store)
    with psycopg.connect(database) as db:
        db.execute("alter table memory rename to gone")
    number, ai = play(store, settings)
    assert store.case(number).state == "cause found" and "HINT" not in ai.questions[0].text
    [said] = [step.text for step in store.steps(number) if step.kind == HINT]
    assert "memory couldn't be read" in said


def test_after_a_crash_it_is_the_same_hint_and_only_once(store, settings):
    old = confirmed(store)
    store.add_case(alarm("INC-010"))
    ai = FakeAI(said_once("INC-010"))
    one = OneCase(store.take_next(), store, settings, ai)
    while not ai.questions:
        one.next()
    say(store, old, False, "Something else", clock=lambda: FIRED - timedelta(hours=1))  # it can't change a case that runs
    store.cut_off(goes_on=3)
    work_on(store.take_next(), store, settings, ai)
    number = store.cases()[0].number
    asked = [question.text for question in ai.questions if question.instructions != AS_THE_JUDGE]
    hints = {text.partition("A HINT")[2].partition("THE RECEIPTS")[0] for text in asked}
    assert len(hints) == 1 and [step.kind for step in store.steps(number)].count(HINT) == 1 and len(asked) > 1


def test_the_exam_has_no_memory_to_learn_from():
    """Its alarms are older than every answer, and it runs with an empty database of its own."""
    from aisre.proof import exam
    source = open(exam.__file__).read()
    assert "throwaway_postgres()" in source and "load_settings" not in source
