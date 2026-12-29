"""An old case changes where it looks first, never what it says."""

from aisre.judge.weigh import INSTRUCTIONS as AS_THE_JUDGE
from tests.promises.test_promise_18 import another_store  # noqa: F401
from tests.step13.conftest import store  # noqa: F401
from tests.step13.test_hint import confirmed, play


def said(store, number):
    causes = [cause.model_dump() for cause in store.causes(number)]
    return store.case(number).state, causes, store.reports(number)[-1].model_dump(), [(one.question, one.value) for one in store.receipts(number)]


def test_with_a_wrong_old_case_planted_the_answer_is_the_same(store, another_store, settings):  # noqa: F811
    lie = "The card company is down, wait for it"
    confirmed(store, right=False, cause=lie)
    with_it, ai = play(store, settings)
    without, plain = play(another_store, settings)
    assert said(store, with_it) == said(another_store, without) and lie in ai.questions[0].text
    judge = lambda one: [question.text for question in one.questions if question.instructions == AS_THE_JUDGE]
    assert judge(ai) == judge(plain) and lie not in str(judge(ai))


def test_a_case_confirmed_after_the_alarm_gives_no_hint(store, settings):  # noqa: F811
    confirmed(store, days=-1)
    _, ai = play(store, settings)
    assert "HINT" not in ai.questions[0].text
