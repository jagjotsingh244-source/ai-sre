"""Not checked, not passed. A check passes, fails, couldn't be done, or doesn't fit this case. Only the first and the last one are good enough for "proven"."""

from datetime import timedelta

import pytest

from aisre.check.each_alarm import came_first
from aisre.check.to_blame import in_time, reaches
from aisre.judge.split_storm import Problem
from tests.step5.practice import idea, run, said
from tests.step6.practice import NOTHING_PICKED, answer, desk
from tests.step7.practice import COMPARED_THE_ORDERS, double_discount
from tests.step9.practice import checks, run_alone

FIRST, LIVE, REACH = "Did the fault come before the alarm?", "Was the change live before the trouble?", "Can the change reach what fails?"


@pytest.mark.parametrize("name", ["auth_alone", "checkout_alone"])
def test_the_same_cause_is_still_proven_for_the_alarms_it_explains(store, settings, name):
    """db-1 has no warning of its own. But another machine's warning names it before these alarms, and that's enough to say yes."""
    run_alone(store, settings, name)
    assert store.case(1).state == "cause found" and store.causes(1)[0].certainty == "proven"
    assert checks(store)[FIRST].ending == "passed"


def test_with_only_one_kind_of_alarm_and_nothing_else_blamed_there_is_no_first():
    here = desk("INC-010")
    assert came_first(here, Problem(0, [1], "checkout"), None).ending == "doesn't fit this case"


def test_a_cause_that_does_not_say_where_it_is_cannot_be_checked():
    here = desk("INC-010")
    assert came_first(here, Problem(0, [1], None), None).ending == "couldn't be done"
    assert came_first(here, Problem(0, [1], "db-9"), None).ending == "couldn't be done"  # nobody ever wrote about it


def test_without_a_failing_start_the_alarm_gives_the_time(store, settings):
    """Nothing fails in INC-013. Its change went live long before the alarm, so that check can still be done."""
    here = desk("INC-013")
    assert here.start is None and in_time(here, here.blamed("90854f3")).ending == "passed"
    late = here.blamed("90854f3")._replace(went_live=here.frozen_at + timedelta(minutes=1))
    assert in_time(here, late).ending == "couldn't be done"
    run(store, settings, double_discount(), name="INC-013", rounds=COMPARED_THE_ORDERS)
    assert store.case(1).state == "cause found" and store.causes(1)[0].certainty == "proven"


def test_without_a_way_through_the_code_nothing_is_proven(store, settings, monkeypatch):
    from aisre.receipts import make
    here = desk("INC-010")
    reach = here.measure("Can it?", "can_reach", change=here.shop.version("c6611ad"))
    assert reaches(here, here.blamed("c6611ad"), reach).ending == "passed"
    assert reaches(here, here.blamed("c6611ad"), None).ending == "couldn't be done"
    assert reaches(here, here.blamed("c6611ad"), reach.model_copy(update={"value": "can't follow"})).ending == "couldn't be done"

    real = make.TOOLS["can_reach"]
    monkeypatch.setitem(make.TOOLS, "can_reach", lambda *a, **k: real(*a, **k)._replace(value="can't follow"))
    good = answer(idea(receipts_for=[2, 3, 4]), action="go back", fault_in="checkout")
    run(store, settings.model_copy(update={"tool_seconds": None}), good, good, rounds=NOTHING_PICKED)
    assert store.case(1).state == "can't tell" and store.causes(1)[0].certainty == "not enough proof"
    assert REACH in " ".join(store.reports(1)[0].missing)


def test_every_check_of_a_proven_cause_stands_in_the_report(store, settings):
    good = answer(idea(receipts_for=[2, 3, 4]), action="go back", fault_in="checkout", how_bad=[said("978 of 2,418 checkout requests failed.", 2)])
    run(store, settings, good, rounds=NOTHING_PICKED)
    assert store.causes(1)[0].certainty == "proven"
    found = checks(store)
    assert {one.ending for one in found.values()} == {"passed", "doesn't fit this case"} and {FIRST, LIVE, REACH} <= found.keys()


def test_a_file_that_is_gone_is_a_check_that_could_not_be_done(store, settings, tmp_path):
    import shutil

    from tests.step2.practice import folder
    shutil.copytree(folder("INC-010"), tmp_path / "INC-010")
    (tmp_path / "INC-010" / "metrics.csv").unlink()
    good = answer(idea(receipts_for=[3, 4]), action="go back", fault_in="checkout")
    run(store, settings.model_copy(update={"incidents_folder": tmp_path}), good, good, rounds=NOTHING_PICKED)
    assert store.causes(1)[0].certainty != "proven" and "Are the records of the bad minutes there?" in " ".join(store.reports(1)[0].missing)
