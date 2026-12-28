"""Promise 10: it stops in time. A fake AI that never stops is cut off by whichever limit comes first."""

import time

import pytest

from aisre.proof.fake_ai import FakeAI, endless, good, slow
from tests.step4.practice import kinds, pick, quick, round_of, run


# 3 calls and $0.11 of every case are kept back for the judge
@pytest.mark.parametrize("limits,rounds,says", [
    ({}, {}, "10 picked tests"),
    ({"ai_calls_per_case": 6}, {"tests": 1}, "3 AI calls"),
    ({}, {"tokens_in": 40_000, "tests": 1}, "$0.14"),
])
def test_tests_calls_and_money(store, settings, limits, rounds, says):
    run(store, settings.model_copy(update=limits), FakeAI(endless(**rounds)))
    assert kinds(store)[-1] == "investigated" and says in store.steps(1)[-1].text
    assert store.case(1).usd <= 0.25 and store.case(1).ai_calls <= 15


def test_time(store, settings):
    began = time.monotonic()
    run(store, quick(settings, investigate_seconds=3), FakeAI([slow(1.2, answer) for answer, _ in zip(endless(tests=1), range(20))]))
    assert time.monotonic() - began < 6
    assert kinds(store)[-1] == "investigated" and "time" in store.steps(1)[-1].text


def test_an_ai_that_never_answers(store, settings):
    began = time.monotonic()
    run(store, quick(settings, investigate_seconds=2), FakeAI([slow(30)]))
    assert time.monotonic() - began < 5 and len(store.receipts(1)) == 5


def test_a_limit_always_says_that_nothing_tried_to_sink_the_favourite(store, settings):
    run(store, settings, FakeAI([good(round_of(pick(service="cart", words=f"w{n}"))) for n in range(20)]))
    assert any(step.kind == "not checked" and "prove its favourite cause wrong" in step.text for step in store.steps(1))
