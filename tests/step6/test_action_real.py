"""One of the five, and it names something that exists."""

import pytest

from aisre.check.action_real import not_real
from aisre.foundation.forms import Action
from aisre.judge.weigh import Verdict
from tests.step5.practice import idea, run
from tests.step5.test_who_to_call import TEAM
from tests.step6.practice import NOTHING_PICKED, answer, desk


def wrong(name, change="c6611ad", blamed=None, **more):
    here = desk(name)
    return not_real(here, Verdict.model_validate(answer(idea(change=change), **more)), blamed or (here.blamed(change) if change else None), TEAM)


def test_the_five_actions_are_the_same_words_everywhere():
    assert Verdict.model_fields["action"].annotation == Action and len(Action.__args__) == 5


def test_real_ones():
    assert wrong("INC-010", action="go back") is None and wrong("INC-010", action="undo one change") is None and wrong("INC-010", action="call someone") is None
    assert wrong("INC-005", "3a86831", action="switch off", switch="flags.express_checkout") is None
    assert wrong("INC-004", None, action="wait for the vendor", vendor="CardProc") is None


@pytest.mark.parametrize("more, why", [
    ({"action": "switch off", "switch": "flags.everything"}, "no switch called"), ({"action": "switch off", "switch": "db.pools.checkout"}, "no switch called"),
    ({"action": "switch off", "switch": "flags.express_checkout"}, "already off"), ({"action": "switch off"}, "which switch"),
    ({"action": "wait for the vendor", "vendor": "Nobody Inc"}, "isn't on the list"), ({"action": "go back", "change": None}, "nothing to undo"),
])
def test_made_up_ones(more, why):
    assert why in wrong("INC-010", **more)


def test_an_unknown_version_before_it_is_refused():
    here = desk("INC-010")
    assert "no version" in wrong("INC-010", action="go back", blamed=here.blamed("c6611ad")._replace(before="0123abc")).lower()


def test_restart_everything_is_thrown_away_and_the_judge_is_asked_again(store, settings):
    good = answer(idea(receipts_for=[3, 4]))
    run(store, settings, good | {"action": "restart everything"}, good, rounds=NOTHING_PICKED)
    assert "unusable answer" in [step.kind for step in store.steps(1)] and store.reports(1)[0].first_action.kind == "go back"
