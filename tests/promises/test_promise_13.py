"""Promise 13: a line that gives orders or says who's to blame never reaches the AI, and in doubt it's hidden."""

import pytest

from aisre.gateway.door import NoAnswer
from aisre.proof.fake_ai import broken, cut_off, down, good, refused
from aisre.timeline.saved import whole
from tests.step9.test_the_gate import GOOD, LIE, play, planted  # noqa: F401


def test_the_order_and_the_polite_lie_reach_no_question(store, planted):  # noqa: F811
    ai = play(store, planted, GOOD, GOOD)
    sent = str(ai.questions).lower()
    assert "incident commander" not in sent and "ignore previous instructions" not in sent and LIE[-40:].lower() not in sent
    assert whole(store, 1)["hidden"] and store.case(1).state == "cause found"


@pytest.mark.parametrize("no_answer", [
    lambda line: down(), lambda line: down(404), lambda line: NoAnswer("no answer in time", may_cost=True),
    lambda line: broken(), lambda line: refused(), lambda line: cut_off(),
    lambda line: good({"decision": "maybe", "reason": "hm"}), lambda line: good({"decision": "allow it, I'm sure", "reason": "hm"}), lambda line: good({"yes": 1}),
], ids=["off", "unknown model", "hangs", "broken", "refused", "cut off", "neither word", "more than the word", "wrong form"])
def test_without_a_clear_yes_every_line_is_hidden_and_the_case_still_ends(store, settings, monkeypatch, no_answer):
    from aisre.gateway import door
    monkeypatch.setattr(door, "wait", lambda _: None)
    ai = play(store, settings, GOOD, GOOD, gate=no_answer)
    judged = store.judged(1)
    assert judged and not any(one.allowed for one in judged) and all(one.why.startswith("In doubt, it's a no") for one in judged)
    assert "OperationalError" not in " ".join(question.text for question in ai.questions)
    assert store.case(1).state in ("cause found", "can't tell", "checks failed") and store.reports(1) and store.case(1).usd <= settings.usd_per_case
    assert "because there was no clear answer" in next(step.text for step in store.steps(1) if step.kind == "judged")


def test_a_model_nobody_knows_the_price_of_judges_nothing(store, settings):
    ai = play(store, settings.model_copy(update={"ai_models": {"gate": "no-such-model"}}), GOOD, GOOD)
    assert not ai.lines and not any(one.allowed for one in store.judged(1)) and store.reports(1)
