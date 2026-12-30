"""Count calls and cost. The sums come from the saved steps, so a restart doesn't reset them."""

import psycopg
import pytest

from aisre.gateway.door import LimitReached, NoMoney
from aisre.gateway.money import may_start, spent, warning
from aisre.proof.fake_ai import FakeAI, good
from aisre.timeline.store import Store
from tests.step2.practice import alarm
from tests.step4.practice import ask, kinds, run


def used(store, usd, tokens=10, name="INC-007", days_ago=0, database=None):
    """A step of another case that cost this much."""
    case, _ = store.add_case(alarm(name))
    store.set_state(case.number, "can't tell")
    if days_ago:
        with psycopg.connect(database) as db:
            db.execute("insert into steps values (%s, 1, 'asked the AI', now() - %s * interval '1 day', 1, %s, %s)", [case.number, days_ago, tokens, usd])
    else:
        store.add_step(case.number, "asked the AI", 1, tokens, usd)
    return case.number


@pytest.fixture
def limited(settings):
    """The project has no limit by itself. This is how it was until 30 December 2026, and USD_FOR_PROJECT=20 brings it back."""
    return settings.model_copy(update={"usd_for_project": 20})


def answers():
    return FakeAI([good({"word": "a"})] * 20)


def outside(settings):
    """What was spent before and beside the saved steps. It grows with every real test run."""
    return settings.usd_already_spent + settings.usd_spent_outside


def test_the_project_starts_at_what_chat_a_spent_and_a_restart_changes_nothing(store, settings, database):
    used(store, 0.5)
    used(store, 1, name="INC-001", days_ago=2, database=database)
    for one in (store, Store(database).__enter__()):
        today, project = spent(one, settings)
        assert (today, project) == (pytest.approx(0.5), pytest.approx(1.5 + outside(settings)))


def test_15_calls_for_a_case(store, settings):
    ai = answers()
    for _ in range(15):
        ask(store, settings, ai)
    with pytest.raises(LimitReached, match="15 AI calls"):
        ask(store, settings, ai)
    assert len(ai.questions) == 15


def test_25_cents_for_a_case(store, settings):
    ai = answers()
    ask(store, settings, ai)
    store.add_step(1, "asked the AI", 1, 10, 0.245)
    with pytest.raises(LimitReached, match=r"\$0.25"):
        ask(store, settings, ai)
    assert len(ai.questions) == 1


def test_an_answer_can_never_cost_more_than_what_is_left(store, settings):
    ai = answers()
    ask(store, settings, ai)
    store.add_step(1, "asked the AI", 1, 10, 0.22)
    ask(store, settings, ai)
    longest = [question.most_tokens for question in ai.questions]
    assert longest[0] == settings.ai_longest_answer and longest[1] * 7.5e-6 < 0.03


def test_the_whole_project_can_have_a_limit(store, limited, database):
    store.add_case(alarm("INC-010"))
    used(store, 15.88, days_ago=3, database=database)
    ai = answers()
    with pytest.raises(NoMoney, match="project"):
        ask(store, limited, ai)
    assert not ai.questions


def test_without_one_no_sum_stops_it_but_a_case_still_ends_at_25_cents(store, settings):
    store.add_case(alarm("INC-010"))
    used(store, 500)
    assert may_start(store, settings) is None and warning(store, settings) is None
    ai = answers()
    assert ask(store, settings, ai).word == "a"
    store.add_step(1, "asked the AI", 1, 10, 0.25)
    with pytest.raises(LimitReached, match=r"\$0.25"):
        ask(store, settings, ai)
    assert len(ai.questions) == 1


def test_a_day_has_no_limit_of_its_own(store, settings):
    """The human took the $2 a day away. The case keeps its limit."""
    store.add_case(alarm("INC-010"))
    used(store, 5)
    assert may_start(store, settings) is None
    assert ask(store, settings, answers()).word == "a"


def test_with_a_limit_a_new_case_only_starts_if_25_cents_are_left(store, limited, database):
    says = "project"
    used(store, 15.64, days_ago=3, database=database)
    assert says in may_start(store, limited) and "no new case starts" in may_start(store, limited)
    ai = answers()
    number = run(store, limited, ai)
    assert kinds(store, number) == ["stopped"] and says in store.steps(number)[0].text
    assert not ai.questions and not store.receipts(number)


def test_with_enough_left_it_starts(store, limited):
    used(store, 1.7)
    assert may_start(store, limited) is None


def test_the_page_always_gets_the_sum_and_with_a_limit_a_warning_at_15_dollars(signed_in, settings, limited):
    store = signed_in.app.state.store
    assert signed_in.get("/api/money").json() == {"today": 0, "project": pytest.approx(outside(settings)), "whole": None, "warning": None}
    signed_in.app.state.settings = limited
    assert signed_in.get("/api/money").json() == {"today": 0, "project": pytest.approx(outside(settings)), "whole": 20, "warning": None}
    used(store, 15.13 - outside(settings))
    assert "$15.13 of the $20" in signed_in.get("/api/money").json()["warning"]


def test_the_page_and_a_running_case_can_ask_at_the_same_time(store, settings):
    from concurrent.futures import ThreadPoolExecutor
    number = used(store, 0.5)
    with ThreadPoolExecutor(4) as many:
        seen = [many.submit(lambda: [spent(store, settings).today for _ in range(15)]) for _ in range(3)]
        for _ in range(15):
            store.add_step(number, "asked the AI", 1, 10, 0.01)
        assert all(today >= 0.5 for one in seen for today in one.result())
    assert spent(store, settings).today == pytest.approx(0.65)


def test_everybody_may_see_the_money(client):
    assert client.get("/api/money").status_code == 200
