"""Six bad answers go in, one for each check. All six get caught, each for its own reason."""

import pytest

from tests.step5.practice import everything
from tests.step6.practice import BAD, shown, try_bad


@pytest.mark.parametrize("name", BAD)
def test_a_bad_answer_is_caught_for_its_own_reason(store, settings, tmp_path, name):
    ai = try_bad(name, store, settings, tmp_path)
    bad, [report] = BAD[name], store.reports(1)
    assert store.case(1).state == bad.state
    assert bad.why in str(report.crossed_out) + str(report.missing)
    assert store.causes(1)[0].certainty != "proven"
    assert report.first_action.kind == "call someone"  # nobody acts on it
    judged = [one for one in ai.questions if "You are the judge" in one.instructions]
    assert len(judged) == 2 and bad.why in judged[1].text and bad.why not in judged[0].text  # it heard why, once


@pytest.mark.parametrize("name", BAD)
def test_nothing_is_hidden(store, settings, tmp_path, name):
    try_bad(name, store, settings, tmp_path)
    assert BAD[name].judged["causes"][0]["sentence"] in shown(store)
    crossed = {one.text for one in store.reports(1)[0].crossed_out}
    assert not crossed & {claim.text for claim in everything(store.reports(1)[0])}


def test_each_one_has_another_reason():
    assert len({bad.why for bad in BAD.values()}) == 6
