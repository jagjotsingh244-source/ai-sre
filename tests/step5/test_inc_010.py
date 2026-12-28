"""INC-010 with what the real AI answered on 28 December 2026: the right cause, in time and for little money. It costs nothing."""

from itertools import islice

from aisre.foundation.cases import work_on
from aisre.proof.fake_ai import FakeAI, endless
from aisre.proof.try_it import good_ai, saved
from tests.step3.practice import receipts
from tests.step5.practice import run


def test_the_saved_run_ends_with_the_right_cause(store, settings):
    run(store, settings, rounds=saved("INC-010"))
    case, first, [report] = store.case(1), store.causes(1)[0], store.reports(1)
    assert case.state == "cause found" and first.change.startswith("c6611ad") and first.family == "config regression"
    assert (report.first_action.kind, report.first_action.target) == ("go back", "version 911fd80b") and not report.crossed_out
    assert "978 of 2,418" in str(report.how_bad) and case.usd < 0.25
    assert "built yet" not in str(store.steps(1))


def test_trying_again_after_a_limit_gets_only_the_judges_answer(store, settings):
    # The investigation is over then, so the judge must not get what was said while investigating
    run(store, settings, rounds=islice(endless(), 20))
    assert store.case(1).state == "stopped" and store.start_again(1)
    ai = FakeAI(good_ai(store.steps(1)))
    # That answer was given for other tests, so it names the wrong receipts. Since step 6 the checks see that
    assert work_on(store.take_next(), store, settings, ai) == "checks failed" and store.reports(1)
    assert all("You are the judge" in one.instructions for one in ai.questions)


def test_normal_is_not_only_the_highest_minute():
    # In a real run the judge read "normal 14" as the usual value. It's the highest one
    desk = receipts("INC-010")
    asked = {"service": "checkout", "start": "2026-11-12T14:03:00Z", "end": "2026-11-12T14:21:00Z"}
    assert desk.measure("How many connections?", "read_number", number="pool_in_use", **asked).normal == "8 to 14, 13:30 to 14:01"
    assert desk.measure("How many may it use?", "read_number", number="pool_size", **asked).normal == "50, 13:30 to 14:01"
