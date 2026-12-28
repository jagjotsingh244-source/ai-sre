"""Is the time right, and can it be to blame?"""

import pytest

from aisre.check.to_blame import cleared
from aisre.foundation.refused import Refused
from tests.step5.practice import idea, run
from tests.step6.practice import NOTHING_PICKED, answer, desk

FUTURE = {"INC-002": "3a86831", "INC-005": "cd8df66", "INC-010": "90854f3"}


@pytest.mark.parametrize("name, change", [("INC-002", "9667caa"), ("INC-005", "3a86831"), ("INC-010", "c6611ad")])
def test_the_guilty_change_is_not_too_late(name, change):
    # The numbers say it broke in the minute of the new version, or before. The first new error line gives the second
    here = desk(name)
    assert here.blamed(change).went_live < here.start.at and cleared(here, here.blamed(change), None) is None


def test_after_the_first_error_line_it_is_too_late():
    here = desk("INC-010")
    late = here.blamed("c6611ad")._replace(went_live=here.start.at.replace(second=2))
    assert "after the trouble had started at 14:03:01" in cleared(here, late, None).why
    assert cleared(here, late._replace(went_live=here.start.at), None) is None


@pytest.mark.parametrize("name, change", FUTURE.items())
def test_a_version_from_the_future_is_refused_though_it_exists(store, settings, name, change):
    with pytest.raises(Refused):
        desk(name).blamed(change)
    bad = answer(idea("This change did it", change=change, receipts_for=[3, 4]))
    run(store, settings, bad, bad, name=name, rounds=NOTHING_PICKED)
    [report] = store.reports(1)
    assert store.case(1).state == "checks failed" and "isn't part of the history" in str(report.crossed_out) and store.causes(1)[0].certainty != "proven"


def test_no_path_means_no_blame_and_cant_follow_clears_nothing():
    here = desk("INC-004")
    reach = here.measure("Can it?", "can_reach", change=here.shop.version("f9aa74f"))
    assert "R1" in cleared(here, here.blamed("f9aa74f"), reach).why
    for value in ("can reach", "can't follow"):
        assert cleared(here, here.blamed("f9aa74f"), reach.model_copy(update={"value": value})) is None
