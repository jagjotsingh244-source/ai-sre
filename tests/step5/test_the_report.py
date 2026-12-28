"""The report: eight parts, put together by code from checked claims."""

import re

import pytest

from aisre.foundation.forms import FirstAction
from tests.step4.practice import round_of
from tests.step5.practice import everything, idea, only, run, verdict

NOTHING_PICKED = [round_of(done=True, favourite=None)]


def report_of(store, settings, name="INC-010", **more):
    run(store, settings, verdict(**more), name=name)
    return store.reports(1)[0]


def test_inc_010_has_all_eight_parts_and_every_claim_has_its_receipt(store, settings):
    report = report_of(store, settings)
    assert all((report.noticed, report.happened, report.how_bad, report.how_we_know, report.not_the_cause, report.not_checked, report.first_action, report.call))
    have = {one.number for one in store.receipts(1)}
    assert all(claim.receipts and set(claim.receipts) <= have for claim in everything(report))
    assert not report.crossed_out
    assert [step.kind for step in store.steps(1)][-2:] == ["checked", "report ready"]


def test_what_nobody_could_check_is_in_the_report(store, settings):
    report = report_of(store, settings)
    assert "Why the database got smaller" in report.not_checked


# One first action

def test_go_back_names_the_version_before_and_the_reason_of_the_change(store, settings):
    action = report_of(store, settings).first_action
    assert (action.kind, action.target) == ("go back", "version 911fd80b")
    assert any("after the db instance downsize" in one for one in action.check_before)


def test_undo_one_change_says_what_can_stay(store, settings):
    run(store, settings, only(idea("The coupon change crashes", change="cd8df66", family="code regression"), action="undo one change"), name="INC-007")
    action = store.reports(1)[0].first_action
    assert action.target == "change cd8df665 by Marcus Lee" and any("1b1b994d" in one for one in action.check_before)


def test_switch_off(store, settings):
    run(store, settings, only(idea("Express checkout was switched on", change="3a86831"), action="switch off", switch="flags.express_checkout"), name="INC-005", rounds=NOTHING_PICKED)
    action = store.reports(1)[0].first_action
    assert (action.kind, action.target) == ("switch off", "flags.express_checkout")


def test_wait_for_the_vendor_comes_with_its_status_page_and_support(store, settings):
    run(store, settings, only(idea("The card company is down", change=None, family="dependency down", receipts_for=[2, 3]), action="wait for the vendor", vendor="cardproc"), name="INC-004", rounds=NOTHING_PICKED)
    action = store.reports(1)[0].first_action
    assert (action.kind, action.target) == ("wait for the vendor", "CardProc (card processor)")
    assert "status.cardproc.example" in str(action.check_before) and "support (at) cardproc.example" in str(action.check_before)


def test_call_someone(store, settings):
    action = report_of(store, settings, action="call someone").first_action
    assert (action.kind, action.target) == ("call someone", "Wei Chen")


@pytest.mark.parametrize("more,why", [
    ({"action": "wait for the vendor", "vendor": "Nobody Inc"}, "isn't on the list"), ({"action": "switch off"}, "which switch"),
    ({"causes": [idea(change=None)]}, "no change"), ({"causes": [idea(change="0000000")]}, "no version"),
])
def test_an_action_that_names_nothing_real_fails_the_check(store, settings, more, why):
    report = report_of(store, settings, **more)
    assert store.case(1).state == "checks failed" and why in str(report.crossed_out) and report.first_action.kind == "call someone"


def test_a_sixth_action_is_refused(store, settings):
    with pytest.raises(ValueError):
        FirstAction(kind="restart everything", check_before=[])
    run(store, settings, verdict(action="restart everything"), verdict())
    assert "unusable answer" in [step.kind for step in store.steps(1)]


def test_no_address_of_a_person_is_in_it(store, settings):
    assert not re.search(r"\w@\w", report_of(store, settings).model_dump_json())
