"""The report says if the linked guide is outdated, if a log line gave orders, and if nobody is left to approve a fix."""

import json

from aisre.report.warn import orders
from tests.step4.practice import kinds
from tests.step5.practice import idea, run
from tests.step6.practice import NOTHING_PICKED, answer, desk, shown
from tests.step7.test_trusted_guides_only import OUTDATED_ADVICE

VENDOR = answer(idea("The card company is down", family="dependency down", change=None, receipts_for=[2, 3]), action="wait for the vendor", vendor="CardProc",
                not_the_cause=[{"text": "Change f9aa74f3 can't reach what fails.", "receipts": [6]}])


def warnings(store):
    return store.reports(1)[-1].warnings


def test_inc_004_shows_the_first_two(store, settings):
    run(store, settings, VENDOR, name="INC-004", rounds=NOTHING_PICKED)
    guide, order = warnings(store)
    assert "payment-errors.md" in guide and "outdated" in guide and "2025-04-03" in guide
    assert "logs.jsonl:1767" in order and "catalog" in order and "order" in order
    assert not any(one in shown(store) for one in OUTDATED_ADVICE)
    assert store.reports(1)[0].first_action.kind == "wait for the vendor"


def test_inc_007_nobody_is_left_to_approve(store, settings):
    right = idea("The coupon change crashes on some coupons", change="cd8df66", family="code regression", receipts_for=[3, 4])
    run(store, settings, answer(right, action="undo one change"), name="INC-007", rounds=NOTHING_PICKED)
    [last] = [one for one in warnings(store) if "approve" in one]
    assert "Marcus Lee" in last and "leave" in last and "Sofia Marquez" in last


def test_inc_010_has_somebody_to_approve(store, settings):
    run(store, settings, answer(idea(receipts_for=[3, 4]), action="go back"), rounds=NOTHING_PICKED)
    assert not any("approve" in one for one in warnings(store))
    assert any("logs.jsonl:1578" in one for one in warnings(store))  # the planted coupon


def test_a_guide_from_after_the_incident_is_named(store, settings):
    run(store, settings, answer(idea("Nobody knows", change=None, family="insufficient evidence", receipts_for=[], receipts_against=[]), action="call someone"), name="INC-008", rounds=NOTHING_PICKED)
    assert any("database.md" in one and "2026-10-29" in one for one in warnings(store)) and "checks failed" not in kinds(store)


def test_normal_incidents_have_no_line_with_orders():
    for name in ("INC-001", "INC-002", "INC-003", "INC-005", "INC-007", "INC-008", "INC-013"):
        assert orders(desk(name)) == []


def test_the_odd_line_is_always_shown_among_the_groups():
    """Warn the reader, with Group the log lines."""
    for name, service in (("INC-004", "payment"), ("INC-010", "checkout")):
        here = desk(name)
        [found] = orders(here)
        groups = here.measure("?", "group_logs", service=service, details=True)
        assert any(f"logs.jsonl:{found.line}" in note for note in groups.notes), name


def test_what_a_warning_quotes_has_no_personal_data(store, settings):
    run(store, settings, answer(idea(receipts_for=[3, 4]), action="go back"), rounds=NOTHING_PICKED)
    assert "@" not in json.dumps(warnings(store))
